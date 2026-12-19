from playwright.sync_api import sync_playwright

# Permintaan Owner (19/12): "kamu benahi semua saja biar semua sinkron" —
# pembersihan bertahap manual terlalu membingungkan. Tombol 🪄 Rapikan
# Otomatis di Kas Perusahaan menjalankan semuanya sekali klik. Yang diuji:
# 1. Hapus otomatis: Masuk Lunas kategori Pendapatan* & Keluar "Pajak PPh
#    Final" lama terhapus; piutang pending & biaya lain SELAMAT.
# 2. Impor 2 file CSV (transaksi + pajak dengan pajak_masa) jalan sekaligus;
#    duplikat terhadap data yang masih ada dilewati; _imporTerakhir terisi
#    (undo tetap tersedia).
# 3. Invoice "Dibayar" otomatis kasManualOk -> temuan Pemeriksaan hilang.
# 4. Pinjaman berjalan tercatat dari kolom opsional (tanpa pencairan,
#    saldo kas tidak bertambah).
# 5. Periode terkunci: catatan lama di periode tutup buku TIDAK dihapus.

CSV_TXN = """tanggal,tipe,jumlah,kategori,keterangan,catatan
2026-03-10,Masuk,110004244,Pendapatan Jasa,TERMIN 1 KLA TEKNOLOGI INDO,BCA Giro CV
2026-04-12,Masuk,20000000,Pendapatan Jasa,NUSANTARA SAKTI BYR RENOV,Mandiri
2026-07-01,Masuk,50000000,Pendapatan Jasa,TERMIN TAMBAHAN NSC,Mandiri
2026-04-20,Keluar,30000,Biaya Lain-lain,BIAYA ADM,BCA Giro CV
2026-09-15,Keluar,5500000,Biaya Bahan,duplikat biaya bahan yg masih ada,uji-dup
"""
# Total Masuk file (180.004.244) sengaja >= Masuk lama yang dihapus
# (173.735.843) supaya tidak tertahan pengaman file terpotong
# (diuji terpisah di test_rapikan_pengaman.py).

CSV_PAJAK = """tanggal,tipe,jumlah,kategori,keterangan,catatan,pajak_masa
2026-04-30,Keluar,1533167,Pajak PPh Final,Setor pajak via MPN billing,Mandiri,2026-03
2026-12-10,Keluar,809955,Pajak PPh Final,Setor pajak via MPN billing,Mandiri,2026-11
"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("dialog", lambda d: d.accept(d.default_value if d.type == "prompt" else None))
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8937/index.html")
    page.wait_for_timeout(1200)

    page.evaluate("""
      () => {
        state.periodeTerkunci = '2026-01';
        // Buang pendapatan demo bawaan: pengaman file terpotong membandingkan
        // Masuk di file vs SEMUA Masuk-lunas-Pendapatan yang akan dihapus,
        // jadi hanya seed tes yang boleh ikut hitungan.
        state.kasUsaha.transactions = state.kasUsaha.transactions.filter(
          t => !(t.tipe === 'Masuk' && (t.kategori || '').startsWith('Pendapatan')));
        state.kasUsaha.transactions.push(
          { id: 'rap-lama1', tipe: 'Masuk', status: 'lunas', tanggal: '2026-06-19',
            jumlah: 72731599, kategori: 'Pendapatan Jasa', keterangan: 'termin 1 manual lama' },
          { id: 'rap-lama2', tipe: 'Masuk', status: 'lunas', tanggal: '2026-10-09',
            jumlah: 101004244, kategori: 'Pendapatan Jasa', keterangan: 'invoice manual lama (dobel)' },
          { id: 'rap-kunci', tipe: 'Masuk', status: 'lunas', tanggal: '2026-01-15',
            jumlah: 9999999, kategori: 'Pendapatan Jasa', keterangan: 'pendapatan periode terkunci' },
          { id: 'rap-piutang', tipe: 'Masuk', status: 'pending', tanggal: '2026-08-06',
            jumlah: 4790000, kategori: 'Pendapatan Jasa', keterangan: 'piutang harus selamat' },
          { id: 'rap-pajak-lama', tipe: 'Keluar', status: 'lunas', tanggal: '2026-12-18',
            jumlah: 7141785, kategori: 'Pajak PPh Final', pajakMasa: '2026-10', keterangan: 'Setor PPh Final 0,5% masa Oktober (klik tombol, bukan uang riil)' },
          { id: 'rap-bahan', tipe: 'Keluar', status: 'lunas', tanggal: '2026-09-15',
            jumlah: 5500000, kategori: 'Biaya Bahan', keterangan: 'biaya bahan harus selamat' });
        state.proyek.push({ id: 'pr-rap', nama: 'KLA RAP', invoices: [
          { id: 'inv-rap', nomor: '050/MC-INV/XII/2026', status: 'dibayar', jumlah: 72731599 }] });
        saveState(); showPage('kasUsaha'); renderKasBook('kasUsaha');
      }
    """)
    n_awal = page.evaluate("state.kasUsaha.transactions.length")
    n_pinj_awal = page.evaluate("(state.pinjamanBank||[]).length")
    saldo_awal = page.evaluate("kasSummary('kasUsaha').saldoAkhir")

    # Buka wizard, unggah 2 file, isi pinjaman
    page.evaluate("document.getElementById('ku_rapikanBtn').click()")
    assert page.evaluate("document.getElementById('rap_runBtn').disabled") is True
    page.set_input_files("#rap_fileTxn", files=[{"name": "impor_kas.csv", "mimeType": "text/csv", "buffer": CSV_TXN.encode()}])
    page.set_input_files("#rap_filePajak", files=[{"name": "impor_pajak.csv", "mimeType": "text/csv", "buffer": CSV_PAJAK.encode()}])
    page.wait_for_timeout(400)
    assert page.evaluate("document.getElementById('rap_runBtn').disabled") is False
    ringkas = page.evaluate("document.getElementById('rap_ringkas').textContent")
    assert "Akan dihapus" in ringkas and "dilewati (periode terkunci)" in ringkas, ringkas
    page.evaluate("""
      () => {
        document.getElementById('rap_pinjBank').value = 'Bank Mandiri (KUM)';
        document.getElementById('rap_pinjPokok').value = '92.411.472';
        document.getElementById('rap_pinjAngsuran').value = '23.102.868';
        document.getElementById('rap_pinjBunga').value = '835.992';
        document.getElementById('rap_pinjTenor').value = '4';
      }
    """)
    page.evaluate("document.getElementById('rap_runBtn').click()")
    page.wait_for_timeout(600)

    ids = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    # 1. Hapus selektif
    assert "rap-lama1" not in ids and "rap-lama2" not in ids, "pendapatan lunas lama harus terhapus"
    assert "rap-pajak-lama" not in ids, "catatan Setor PPh lama harus terhapus"
    assert "rap-piutang" in ids and "rap-bahan" in ids, "piutang & biaya bahan harus selamat"
    # 5. Periode terkunci selamat
    assert "rap-kunci" in ids, "pendapatan di periode tutup buku TIDAK boleh terhapus"
    print("Skenario 1+5 (hapus selektif; pending/biaya/periode terkunci selamat) OK")

    # 2. Impor: 5 baris txn (1 duplikat biaya bahan dilewati -> 4) + 2 pajak = 6 baru
    impor = page.evaluate("state.kasUsaha.transactions.filter(t => (t.catatan||'').includes('impor e-statement'))")
    assert len(impor) == 6, f"harus 6 baris baru terimpor (dup dilewati): {len(impor)}"
    assert sum(1 for t in impor if t["jumlah"] == 5500000) == 0, "duplikat biaya bahan tidak boleh ikut"
    assert page.evaluate("pphFinalDisetorMasa('2026-03')") == 1533167
    assert page.evaluate("pphFinalDisetorMasa('2026-11')") == 809955
    assert page.evaluate("pphFinalDisetorMasa('2026-10')") == 0, "setoran lama masa 2026-10 harus hilang"
    assert page.evaluate("(state._imporTerakhir||{}).ids.length") == 6, "undo impor harus tersedia"
    print("Skenario 2 (impor 2 file sekaligus, dedup & pajak_masa jalan, undo tersedia) OK")

    # 3. Invoice ditandai
    assert page.evaluate("state.proyek.find(p => p.id === 'pr-rap').invoices[0].kasManualOk") is True
    temuan = page.evaluate("computePemeriksaanIntegrasi().find(t => t.fix === 'invoiceKas')")
    assert not temuan or not any(x["inv"]["id"] == "inv-rap" for x in temuan["data"])
    print("Skenario 3 (invoice Dibayar otomatis kasManualOk) OK")

    # 4. Pinjaman tercatat tanpa pencairan
    pinj = page.evaluate("state.pinjamanBank[state.pinjamanBank.length - 1]")
    assert page.evaluate("(state.pinjamanBank||[]).length") == n_pinj_awal + 1
    assert pinj["bank"] == "Bank Mandiri (KUM)" and pinj["pokok"] == 92411472
    assert pinj["angsuranPokok"] == 23102868 and pinj["bungaBulan"] == 835992 and pinj["tenorBulan"] == 4
    assert not page.evaluate("state.kasUsaha.transactions.some(t => t.kategori === 'Pencairan Pinjaman Bank')"), \
        "tidak boleh ada pencairan tercatat (pinjaman lama)"
    print("Skenario 4 (pinjaman berjalan tercatat, tanpa pencairan) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_rapikan_otomatis")
