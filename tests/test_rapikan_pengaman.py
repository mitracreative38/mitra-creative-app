from playwright.sync_api import sync_playwright

# Pengaman insiden 19/12: unduhan CSV yang terpotong membuat Rapikan Otomatis
# menghapus semua pendapatan lama lalu hanya mengisi sebagian -> laporan minus
# besar. Yang diuji:
# 1. File terpotong (Masuk di file < Masuk yang akan dihapus) -> muncul
#    peringatan ketik-LANJUT; tanpa ketikan itu TIDAK ADA data berubah dan
#    modal tetap terbuka.
# 2. Ringkasan modal menampilkan peringatan merah "file terpotong".
# 3. Pemaksaan sadar: ketik LANJUT -> wizard tetap bisa jalan (kasus sah:
#    catatan lama memang lebih besar karena dobel).
# 4. File utuh (Masuk file >= Masuk dihapus) -> tidak ada prompt sama sekali,
#    wizard langsung jalan seperti biasa.

CSV_TERPOTONG = """tanggal,tipe,jumlah,kategori,keterangan,catatan
2026-01-05,Masuk,10000000,Pendapatan Jasa,TERMIN AWAL SAJA (file terpotong),Mandiri
"""

CSV_UTUH = """tanggal,tipe,jumlah,kategori,keterangan,catatan
2026-01-05,Masuk,10000000,Pendapatan Jasa,TERMIN AWAL,Mandiri
2026-06-10,Masuk,165000000,Pendapatan Jasa,PELUNASAN PROYEK,Mandiri
"""

SEED = """
  () => {
    state.periodeTerkunci = '';
    state.kasUsaha.transactions.push(
      { id: 'pg-lama1', tipe: 'Masuk', status: 'lunas', tanggal: '2026-05-01',
        jumlah: 100000000, kategori: 'Pendapatan Jasa', keterangan: 'termin manual lama' },
      { id: 'pg-lama2', tipe: 'Masuk', status: 'lunas', tanggal: '2026-08-01',
        jumlah: 73000000, kategori: 'Pendapatan Proyek', keterangan: 'invoice manual lama' },
      { id: 'pg-bahan', tipe: 'Keluar', status: 'lunas', tanggal: '2026-09-15',
        jumlah: 4400000, kategori: 'Biaya Bahan', keterangan: 'biaya harus selamat' });
    saveState(); showPage('kasUsaha'); renderKasBook('kasUsaha');
  }
"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    dialogs = []
    mode = {"prompt": None}  # None = batalkan prompt; "LANJUT" = ketik LANJUT

    def on_dialog(d):
        dialogs.append((d.type, d.message))
        if d.type == "prompt":
            if mode["prompt"] is None:
                d.dismiss()
            else:
                d.accept(mode["prompt"])
        else:
            d.accept()

    page.on("dialog", on_dialog)
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8937/index.html")
    page.wait_for_timeout(1200)
    page.evaluate(SEED)
    n_awal = page.evaluate("state.kasUsaha.transactions.length")

    # --- Skenario 1+2: file terpotong -> peringatan merah + ditahan ---
    page.evaluate("document.getElementById('ku_rapikanBtn').click()")
    page.set_input_files("#rap_fileTxn", files=[{"name": "terpotong.csv", "mimeType": "text/csv", "buffer": CSV_TERPOTONG.encode()}])
    page.wait_for_timeout(400)
    ringkas = page.evaluate("document.getElementById('rap_ringkas').textContent")
    assert "kemungkinan file terpotong" in ringkas, f"ringkasan harus memperingatkan file terpotong: {ringkas}"
    dialogs.clear()
    page.evaluate("document.getElementById('rap_runBtn').click()")
    page.wait_for_timeout(500)
    assert any(t == "prompt" and "terpotong" in m for t, m in dialogs), f"harus muncul prompt pengaman: {dialogs}"
    assert not any(t == "confirm" for t, m in dialogs), "tanpa LANJUT tidak boleh sampai konfirmasi jalan"
    ids = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    assert "pg-lama1" in ids and "pg-lama2" in ids, "ditahan = tidak ada yang terhapus"
    assert page.evaluate("state.kasUsaha.transactions.length") == n_awal, "ditahan = tidak ada yang berubah"
    assert page.evaluate("document.getElementById('rapikanModal').classList.contains('open')"), "modal tetap terbuka"
    print("Skenario 1+2 (file terpotong: peringatan merah + ditahan tanpa perubahan) OK")

    # --- Skenario 3: ketik LANJUT -> tetap bisa jalan (pemaksaan sadar) ---
    mode["prompt"] = "LANJUT"
    dialogs.clear()
    page.evaluate("document.getElementById('rap_runBtn').click()")
    page.wait_for_timeout(600)
    ids = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    assert "pg-lama1" not in ids and "pg-lama2" not in ids, "dengan LANJUT penghapusan jalan"
    assert "pg-bahan" in ids, "biaya tetap selamat"
    impor = page.evaluate("state.kasUsaha.transactions.filter(t => (t.catatan||'').includes('impor e-statement')).length")
    assert impor == 1, f"1 baris file terpotong terimpor: {impor}"
    print("Skenario 3 (ketik LANJUT: wizard tetap bisa dijalankan dengan sadar) OK")

    # --- Skenario 4: file utuh -> tanpa prompt, langsung jalan ---
    page.evaluate("""
      () => {
        state.kasUsaha.transactions = state.kasUsaha.transactions.filter(t => !(t.catatan||'').includes('impor e-statement'));
        state.kasUsaha.transactions.push(
          { id: 'pg-lama3', tipe: 'Masuk', status: 'lunas', tanggal: '2026-05-01',
            jumlah: 150000000, kategori: 'Pendapatan Jasa', keterangan: 'termin manual lama 2' });
        saveState(); renderKasBook('kasUsaha');
      }
    """)
    mode["prompt"] = None
    page.evaluate("document.getElementById('ku_rapikanBtn').click()")
    page.set_input_files("#rap_fileTxn", files=[{"name": "utuh.csv", "mimeType": "text/csv", "buffer": CSV_UTUH.encode()}])
    page.wait_for_timeout(400)
    ringkas = page.evaluate("document.getElementById('rap_ringkas').textContent")
    assert "kemungkinan file terpotong" not in ringkas, f"file utuh tidak boleh diperingatkan: {ringkas}"
    dialogs.clear()
    page.evaluate("document.getElementById('rap_runBtn').click()")
    page.wait_for_timeout(600)
    assert not any(t == "prompt" for t, m in dialogs), f"file utuh tidak boleh memicu prompt: {dialogs}"
    ids = page.evaluate("state.kasUsaha.transactions.map(t => t.id)")
    assert "pg-lama3" not in ids, "file utuh: penghapusan jalan normal"
    impor = page.evaluate("state.kasUsaha.transactions.filter(t => (t.catatan||'').includes('impor e-statement')).length")
    assert impor == 2, f"2 baris file utuh terimpor: {impor}"
    print("Skenario 4 (file utuh: tanpa prompt, jalan normal) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_rapikan_pengaman")
