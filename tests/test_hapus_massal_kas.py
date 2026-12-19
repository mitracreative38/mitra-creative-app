from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-19): catatan pendapatan lama di Kas Perusahaan
# (89 transaksi, banyak dobel internal) harus diganti data impor e-statement
# bank. Menghapus satu per satu menyiksa -> fitur "pilih banyak + Hapus
# Terpilih" di tabel Kas Perusahaan & Kas Pribadi, plus tombol "Sudah
# Tercatat (impor/bank)" di Pemeriksaan Integrasi supaya invoice Dibayar
# yang kas-nya dihapus TIDAK dibuatkan ulang (dobel lagi). Yang diuji:
# 1. Centang 2 transaksi -> tombol muncul dgn hitungan; hapus -> keduanya
#    hilang, yang tidak dicentang tetap ada.
# 2. Filter tipe Masuk + "pilih semua yang tampil" -> hanya Masuk terhapus.
# 3. Periode terkunci: transaksi di periode tutup buku dilewati (tidak ikut
#    terhapus), transaksi lain tetap terhapus.
# 4. Kas Pribadi: hapus massal txn bertautan -> pasangan otomatis di Kas
#    Perusahaan ikut terhapus.
# 5. Pemeriksaan Integrasi: invoice "Dibayar" tanpa kas -> klik "Sudah
#    Tercatat (impor/bank)" -> kasManualOk, temuan hilang, tidak muncul lagi.

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("dialog", lambda d: d.accept(d.default_value if d.type == "prompt" else None))
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8937/index.html")
    page.wait_for_timeout(1200)

    # ===== 1. Centang 2 transaksi -> hapus terpilih =====
    page.evaluate("""
      () => {
        ['hm-a','hm-b','hm-c'].forEach((id, i) => state.kasUsaha.transactions.push({
          id, tipe: 'Masuk', status: 'lunas', tanggal: '2026-09-0' + (i+1),
          jumlah: 1000000 * (i+1), kategori: 'Pendapatan Jasa', keterangan: 'uji hapus massal ' + id }));
        saveState(); showPage('kasUsaha'); renderKasBook('kasUsaha');
      }
    """)
    n_awal = page.evaluate("state.kasUsaha.transactions.length")
    assert page.evaluate("document.getElementById('ku_bulkDelBtn').style.display") == "none"
    page.evaluate("""
      () => ['hm-a','hm-b'].forEach(id => {
        const box = document.querySelector(`#ku_table input.sel-txn[data-selid="${id}"]`);
        box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
      })
    """)
    assert page.evaluate("document.getElementById('ku_bulkDelCount').textContent") == "2"
    assert page.evaluate("document.getElementById('ku_bulkDelBtn').style.display") != "none"
    page.evaluate("document.getElementById('ku_bulkDelBtn').click()")
    page.wait_for_timeout(300)
    sisa_id = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    assert "hm-a" not in sisa_id and "hm-b" not in sisa_id and "hm-c" in sisa_id
    assert page.evaluate("state.kasUsaha.transactions.length") == n_awal - 2
    print("Skenario 1 (centang 2 -> hapus terpilih, sisanya aman) OK")

    # ===== 2. Filter Masuk + pilih semua yang tampil =====
    page.evaluate("""
      () => {
        state.kasUsaha.transactions.push({ id: 'hm-keluar', tipe: 'Keluar', status: 'lunas',
          tanggal: '2026-09-09', jumlah: 777000, kategori: 'Biaya Bahan', keterangan: 'keluar aman' });
        document.getElementById('ku_filterTipe').value = 'Masuk';
        renderKasBook('kasUsaha');
      }
    """)
    n_masuk = page.evaluate("state.kasUsaha.transactions.filter(t => t.tipe === 'Masuk').length")
    page.evaluate("""
      () => { const sa = document.getElementById('ku_selAll');
        sa.checked = true; sa.dispatchEvent(new Event('change', { bubbles: true })); }
    """)
    assert page.evaluate("document.getElementById('ku_bulkDelCount').textContent") == str(n_masuk)
    page.evaluate("document.getElementById('ku_bulkDelBtn').click()")
    page.wait_for_timeout(300)
    assert page.evaluate("state.kasUsaha.transactions.filter(t => t.tipe === 'Masuk').length") == 0
    assert "hm-keluar" in page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    page.evaluate("document.getElementById('ku_filterTipe').value = ''; renderKasBook('kasUsaha');")
    print("Skenario 2 (filter Masuk + pilih semua -> hanya Masuk terhapus) OK")

    # ===== 3. Periode terkunci dilewati =====
    page.evaluate("""
      () => {
        state.periodeTerkunci = '2026-01';
        state.kasUsaha.transactions.push(
          { id: 'hm-lock', tipe: 'Keluar', status: 'lunas', tanggal: '2026-01-15',
            jumlah: 50000, kategori: 'Biaya Bahan', keterangan: 'periode terkunci' },
          { id: 'hm-free', tipe: 'Keluar', status: 'lunas', tanggal: '2026-09-20',
            jumlah: 60000, kategori: 'Biaya Bahan', keterangan: 'periode bebas' });
        saveState(); renderKasBook('kasUsaha');
        ['hm-lock','hm-free'].forEach(id => {
          const box = document.querySelector(`#ku_table input.sel-txn[data-selid="${id}"]`);
          box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
        });
        document.getElementById('ku_bulkDelBtn').click();
      }
    """)
    page.wait_for_timeout(300)
    ids = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    assert "hm-lock" in ids, "transaksi periode terkunci TIDAK boleh terhapus"
    assert "hm-free" not in ids, "transaksi periode bebas harus terhapus"
    page.evaluate("state.periodeTerkunci = ''; saveState();")
    print("Skenario 3 (periode tutup buku dilewati, sisanya terhapus) OK")

    # ===== 4. Kas Pribadi: pasangan otomatis ikut terhapus =====
    page.evaluate("""
      () => {
        const t = { id: 'hm-priv', tipe: 'Masuk', tanggal: '2026-09-21', jumlah: 2500000,
          kategori: 'Prive/Gaji Owner', keterangan: 'prive uji', extra: 'Kas Usaha' };
        state.kasPribadi.transactions.push(t);
        syncKasPribadiKeUsaha(t); saveState(); showPage('kasPribadi'); renderKasBook('kasPribadi');
      }
    """)
    assert page.evaluate("state.kasUsaha.transactions.some(t => t.sumberPribadiId === 'hm-priv')")
    page.evaluate("""
      () => {
        const box = document.querySelector(`#kp_table input.sel-txn[data-selid="hm-priv"]`);
        box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true }));
        document.getElementById('kp_bulkDelBtn').click();
      }
    """)
    page.wait_for_timeout(300)
    assert not page.evaluate("state.kasPribadi.transactions.some(t => t.id === 'hm-priv')")
    assert not page.evaluate("state.kasUsaha.transactions.some(t => t.sumberPribadiId === 'hm-priv')"), \
        "pasangan otomatis di Kas Perusahaan harus ikut terhapus"
    print("Skenario 4 (Kas Pribadi massal: pasangan otomatis ikut terhapus) OK")

    # ===== 5. Pemeriksaan: tandai invoice Sudah Tercatat (impor/bank) =====
    page.evaluate("""
      () => {
        state.proyek.push({ id: 'pr-hm', nama: 'Proyek Uji Impor', invoices: [
          { id: 'inv-hm', nomor: '099/MC-INV/XII/2026', status: 'dibayar', jumlah: 12345678 }] });
        saveState();
      }
    """)
    temuan = page.evaluate("computePemeriksaanIntegrasi().find(t => t.fix === 'invoiceKas')")
    assert temuan and any(x["inv"]["id"] == "inv-hm" for x in temuan["data"]), "temuan invoice tanpa kas harus muncul"
    page.evaluate("""
      () => { showPage('dashboard'); renderPemeriksaanIntegrasi();
        document.querySelector('[data-fix-invoice-kas-sudah]').click(); }
    """)
    page.wait_for_timeout(300)
    assert page.evaluate("state.proyek.find(p => p.id === 'pr-hm').invoices[0].kasManualOk") is True
    temuan2 = page.evaluate("computePemeriksaanIntegrasi().find(t => t.fix === 'invoiceKas')")
    assert not temuan2 or not any(x["inv"]["id"] == "inv-hm" for x in temuan2["data"]), \
        "invoice bertanda kasManualOk tidak boleh diminta dicatat ulang"
    # tombol lama "Catat ke Kas" tidak boleh ikut membuat txn utk invoice bertanda
    n_kas = page.evaluate("state.kasUsaha.transactions.length")
    page.evaluate("renderPemeriksaanIntegrasi()")
    assert page.evaluate("state.kasUsaha.transactions.length") == n_kas
    print("Skenario 5 (tandai Sudah Tercatat -> invoice tidak dibuatkan kas ulang) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_hapus_massal_kas")
