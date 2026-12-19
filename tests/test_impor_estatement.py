from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-19): banyak transaksi bank belum tercatat;
# takut impor e-statement membuat catatan chaos/dobel (omzet menggelembung
# -> pajak ikut naik). Fitur: tombol "Impor e-Statement" (Kas Perusahaan &
# Kas Pribadi) menerima CSV, pratinjau dulu, DUPLIKAT otomatis dilewati
# (tanggal+tipe+jumlah, per-kemunculan), baris tidak valid ditolak, dan
# impor terakhir bisa dibatalkan. Yang diuji:
# 1. Pratinjau: 1 duplikat terdeteksi, 3 baru, 1 tidak valid.
# 2. Impor -> hanya 3 baris baru masuk; kategori & catatan benar; duplikat
#    tidak dobel; Laba Rugi: bunga pinjaman jadi beban, pokok TIDAK.
# 3. Upload ulang CSV yang sama -> semua jadi duplikat, tombol nonaktif;
#    centang "impor juga duplikat" -> tombol aktif lagi.
# 4. Batalkan impor terakhir -> 3 transaksi hilang lagi.
# 5. Tombol di Kas Pribadi membuka modal dengan judul Kas Pribadi.

CSV = """tanggal,tipe,jumlah,kategori,keterangan,catatan,pajak_masa
2026-03-05,Masuk,7000000,Pendapatan Jasa,"pembayaran klien dup, sudah ada",BCA,
2026-03-10,Masuk,10000000,Pendapatan Jasa,"NS BYR RENOV, klien baru",Mandiri,
2026-03-25,Keluar,23102868,Angsuran Pokok Pinjaman,Angsuran pokok KUM Mandiri,Mandiri KUM,
2026-03-25,Keluar,835992,Beban Bunga Pinjaman,Bunga KUM Mandiri,Mandiri KUM,
2026-04-30,Keluar,1533167,Pajak PPh Final,Setor PPh Final 0.5% via MPN,Mandiri,2026-03
31-03-2026,Masuk,5000000,Pendapatan Jasa,tanggal salah format,x,
"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("dialog", lambda d: d.accept())
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8937/index.html")
    page.wait_for_timeout(1200)

    page.evaluate("""
      () => {
        state.kasUsaha.transactions.push({ id: 'dup-1', tipe: 'Masuk', status: 'lunas',
          tanggal: '2026-03-05', jumlah: 7000000, kategori: 'Pendapatan Jasa', keterangan: 'sudah tercatat manual' });
        saveState(); showPage('kasUsaha');
      }
    """)
    n_awal = page.evaluate("state.kasUsaha.transactions.length")

    # ===== 1. Pratinjau =====
    page.evaluate("document.querySelector('[data-impor-kas=\"kasUsaha\"]').click()")
    page.set_input_files("#imp_file", files=[{"name": "estatement.csv", "mimeType": "text/csv", "buffer": CSV.encode()}])
    page.wait_for_timeout(400)
    ringkas = page.evaluate("document.getElementById('imp_ringkas').textContent")
    assert "Baru: 4" in ringkas and "Duplikat (sudah ada di kas): 1" in ringkas and "Tidak valid: 1" in ringkas, ringkas
    assert page.evaluate("document.getElementById('imp_submitBtn').textContent") == "Impor 4 transaksi"
    tabel = page.evaluate("document.querySelector('#imp_previewTable tbody').textContent")
    assert "duplikat — dilewati" in tabel and tabel.count("BARU") == 4, tabel[:200]
    print("Skenario 1 (pratinjau: 4 baru, 1 duplikat, 1 tidak valid) OK")

    # ===== 2. Impor =====
    page.evaluate("document.getElementById('imp_submitBtn').click()")
    page.wait_for_timeout(400)
    n_kini = page.evaluate("state.kasUsaha.transactions.length")
    assert n_kini == n_awal + 4, f"harus bertambah tepat 4: {n_awal} -> {n_kini}"
    baru = page.evaluate("state.kasUsaha.transactions.filter(t => (t.catatan||'').includes('impor e-statement'))")
    assert len(baru) == 4 and all(t["status"] == "lunas" for t in baru)
    assert sum(1 for t in baru if t["jumlah"] == 7000000) == 0, "duplikat 7jt tidak boleh ikut"
    beban_bunga = page.evaluate("""
      state.kasUsaha.transactions.filter(t => t.kategori === 'Beban Bunga Pinjaman').reduce((s,t)=>s+t.jumlah,0)
    """)
    assert beban_bunga == 835992
    # pokok pinjaman tidak boleh masuk Laba Rugi (KATEGORI_NON_LABA_RUGI)
    ada_pokok_di_lr = page.evaluate("""
      () => { const lr = computeLabaRugi('2026-03-01','2026-03-31');
        const tot = JSON.stringify(lr);
        return tot.includes('23102868'); }
    """)
    assert not ada_pokok_di_lr, "angsuran POKOK tidak boleh muncul sebagai beban Laba Rugi"
    setor = page.evaluate("pphFinalDisetorMasa('2026-03')")
    assert setor == 1533167, f"pajak_masa harus membuat setoran terhitung Disetor utk masa 2026-03: {setor}"
    print("Skenario 2 (impor 4 baris; duplikat dilewati; pokok di luar LR; pajak_masa tertaut tab Pajak) OK")

    # ===== 3. Upload ulang -> semua duplikat; forceDup mengaktifkan lagi =====
    page.evaluate("document.querySelector('[data-impor-kas=\"kasUsaha\"]').click()")
    page.set_input_files("#imp_file", files=[{"name": "estatement.csv", "mimeType": "text/csv", "buffer": CSV.encode()}])
    page.wait_for_timeout(400)
    ringkas2 = page.evaluate("document.getElementById('imp_ringkas').textContent")
    assert "Baru: 0" in ringkas2 and "Duplikat (sudah ada di kas): 5" in ringkas2, ringkas2
    assert page.evaluate("document.getElementById('imp_submitBtn').disabled"), "tanpa baris baru tombol harus nonaktif"
    page.evaluate("document.getElementById('imp_forceDup').click()")
    page.wait_for_timeout(150)
    assert not page.evaluate("document.getElementById('imp_submitBtn').disabled")
    assert page.evaluate("document.getElementById('imp_submitBtn').textContent") == "Impor 5 transaksi"
    page.evaluate("document.getElementById('imp_forceDup').click()")  # matikan lagi, jangan impor
    page.evaluate("closeModals()")
    print("Skenario 3 (upload ulang semua terdeteksi duplikat; forceDup opsional) OK")

    # ===== 4. Batalkan impor terakhir =====
    page.evaluate("document.querySelector('[data-impor-kas=\"kasUsaha\"]').click()")
    page.wait_for_timeout(200)
    assert page.evaluate("document.getElementById('imp_undoBtn').style.display") != "none"
    page.evaluate("document.getElementById('imp_undoBtn').click()")
    page.wait_for_timeout(400)
    assert page.evaluate("state.kasUsaha.transactions.length") == n_awal, "undo harus mengembalikan jumlah transaksi"
    assert page.evaluate("state.kasUsaha.transactions.filter(t => (t.catatan||'').includes('impor e-statement')).length") == 0
    print("Skenario 4 (batalkan impor terakhir menghapus 3 transaksi impor) OK")

    # ===== 5. Tombol Kas Pribadi =====
    page.evaluate("closeModals(); showPage('kasPribadi')")
    page.wait_for_timeout(150)
    page.evaluate("document.querySelector('[data-impor-kas=\"kasPribadi\"]').click()")
    judul = page.evaluate("document.getElementById('imporKasTitle').textContent")
    assert "Kas Pribadi" in judul, judul
    page.evaluate("closeModals()")
    print("Skenario 5 (impor tersedia juga di Kas Pribadi) OK")

    js_errors = [e for e in errors if "favicon" not in e and "Failed to load resource" not in e]
    assert not js_errors, f"Error JS: {js_errors}"
    print()
    print("SEMUA SKENARIO PASS (5 skenario)")
    browser.close()
