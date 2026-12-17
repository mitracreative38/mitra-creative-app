from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-17): "di laporan keuangan tidak ada pinjaman
# bank, saya masih ada tanggungan di pinjaman bank" -- fitur Pinjaman Bank /
# Leasing di Kas Perusahaan, terintegrasi laporan keuangan:
# - Pencairan pinjaman = Kas Masuk tapi BUKAN pendapatan (Laba Rugi bersih).
# - Angsuran: pokok = bukan beban (mengurangi sisa pinjaman di Neraca),
#   bunga = beban Laba Rugi.
# - Neraca: kewajiban = Utang Usaha + Sisa Pokok Pinjaman Bank; Modal =
#   Aset - Total Kewajiban; ikut di cetakan Laporan Keuangan & Tutup Buku.
# Yang diuji:
# 1. Catat pinjaman baru + centang pencairan -> Kas Masuk kategori
#    "Pencairan Pinjaman Bank"; pendapatan Laba Rugi TIDAK ikut naik.
# 2. Bayar angsuran (pokok 2jt + bunga 500rb) -> 2 Kas Keluar; sisa pokok
#    berkurang hanya oleh pokok; beban Laba Rugi hanya bertambah bunga.
# 3. Neraca & cetakan laporan: baris Pinjaman Bank; Modal = Aset - Kewajiban.
# 4. Pinjaman lama tanpa pencairan; bayar sampai lunas -> badge Lunas,
#    tombol bayar hilang; bayar pokok > sisa -> ada konfirmasi.
# 5. Hapus pinjaman -> kewajiban hilang dari Neraca, transaksi Kas tetap.

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    dialogs = []
    respons_queue = []
    def on_dialog(d):
        dialogs.append(f"{d.type}:{d.message[:300]}")
        aksi = respons_queue.pop(0) if respons_queue else "accept"
        (d.dismiss if aksi == "dismiss" else d.accept)()
    page.on("dialog", on_dialog)
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.goto("http://localhost:8939/index.html")
    page.wait_for_timeout(1200)
    page.evaluate("showPage('kasUsaha')")
    page.wait_for_timeout(200)

    hari_ini = page.evaluate("hariIniIso()")
    lr0 = page.evaluate(f"computeLabaRugi('{hari_ini}','{hari_ini}')")

    # ===== 1. Catat pinjaman baru + pencairan =====
    page.evaluate("document.getElementById('pb_addBtn').click()")
    page.wait_for_timeout(200)
    page.fill("#pb_bank", "BRI")
    page.fill("#pb_keterangan", "KUR modal kerja")
    page.fill("#pb_pokok", "50000000")
    page.fill("#pb_angsuranPokok", "2000000")
    page.fill("#pb_bungaBulan", "500000")
    page.fill("#pb_tenor", "25")
    page.check("#pb_catatCair")
    page.evaluate("document.querySelector('#pinjamanForm button[type=submit]').click()")
    page.wait_for_timeout(400)
    pb = page.evaluate("state.pinjamanBank[0]")
    assert pb and pb["pokok"] == 50000000 and pb["angsuranPokok"] == 2000000, f"pinjaman salah: {pb}"
    cair = page.evaluate("state.kasUsaha.transactions.find(t=>t.kategori==='Pencairan Pinjaman Bank')")
    assert cair and cair["jumlah"] == 50000000 and cair["tipe"] == "Masuk" and cair["sumberPinjamanId"] == pb["id"], f"pencairan salah: {cair}"
    lr1 = page.evaluate(f"computeLabaRugi('{hari_ini}','{hari_ini}')")
    assert lr1["pendapatan"] == lr0["pendapatan"], f"pencairan pinjaman TIDAK boleh menaikkan pendapatan: {lr0['pendapatan']} -> {lr1['pendapatan']}"
    print("Skenario 1 (pencairan masuk Kas, bukan pendapatan Laba Rugi) OK")

    # ===== 2. Bayar angsuran pokok+bunga =====
    page.evaluate("document.querySelector('[data-bayar-pinjaman]').click()")
    page.wait_for_timeout(200)
    assert page.evaluate("document.getElementById('bayarAngsuranModal').classList.contains('open')")
    # prefill dari angsuranPokok & bungaBulan
    assert page.evaluate("parseNumberInput(document.getElementById('ba_pokok').value)") == 2000000
    assert page.evaluate("parseNumberInput(document.getElementById('ba_bunga').value)") == 500000
    page.evaluate("document.querySelector('#bayarAngsuranForm button[type=submit]').click()")
    page.wait_for_timeout(400)
    sisa = page.evaluate("pinjamanSisa(state.pinjamanBank[0])")
    assert sisa == 48000000, f"sisa pokok harus 48jt (pokok saja yang mengurangi): {sisa}"
    tx_pokok = page.evaluate("state.kasUsaha.transactions.find(t=>t.kategori==='Angsuran Pokok Pinjaman')")
    tx_bunga = page.evaluate("state.kasUsaha.transactions.find(t=>t.kategori==='Beban Bunga Pinjaman')")
    assert tx_pokok["jumlah"] == 2000000 and tx_bunga["jumlah"] == 500000, "2 transaksi kas keluar pokok+bunga"
    lr2 = page.evaluate(f"computeLabaRugi('{hari_ini}','{hari_ini}')")
    assert lr2["beban"] - lr1["beban"] == 500000, f"beban hanya boleh naik sebesar bunga (500rb): {lr2['beban'] - lr1['beban']}"
    print("Skenario 2 (angsuran: pokok kurangi pinjaman, hanya bunga jadi beban) OK")

    # ===== 3. Neraca & cetakan =====
    nr = page.evaluate(f"computeNeraca('{hari_ini}')")
    assert nr["utangBank"] == 48000000, f"utang bank di neraca: {nr['utangBank']}"
    assert nr["totalKewajiban"] == nr["utangUsaha"] + nr["utangBank"], "total kewajiban = utang usaha + utang bank"
    assert nr["modalPemilik"] == nr["totalAset"] - nr["totalKewajiban"], "modal = aset - kewajiban"
    page.evaluate("document.getElementById('lr_mulai').value = hariIniIso(); document.getElementById('lr_selesai').value = hariIniIso(); document.getElementById('nr_tanggal').value = hariIniIso();")
    html_lap = page.evaluate("buildLaporanKeuanganPrintHtml()")
    assert "Pinjaman Bank / Leasing (sisa pokok)" in html_lap and "Rp 48.000.000" in html_lap, "cetakan laporan harus memuat pinjaman bank"
    print("Skenario 3 (Neraca + cetakan laporan keuangan memuat pinjaman bank) OK")

    # ===== 4. Pinjaman lama tanpa pencairan; lunasi; konfirmasi kelebihan =====
    n_txn = page.evaluate("state.kasUsaha.transactions.length")
    page.evaluate("document.getElementById('pb_addBtn').click()")
    page.wait_for_timeout(200)
    page.fill("#pb_bank", "BCA")
    page.fill("#pb_pokok", "3000000")  # sisa pokok pinjaman lama
    page.evaluate("document.querySelector('#pinjamanForm button[type=submit]').click()")
    page.wait_for_timeout(300)
    assert page.evaluate("state.kasUsaha.transactions.length") == n_txn, "tanpa centang pencairan tidak ada kas masuk"
    # bayar lebih besar dari sisa -> confirm (accept) lalu lunas
    pid = page.evaluate("state.pinjamanBank.find(x=>x.bank==='BCA').id")
    page.evaluate(f"document.querySelector('[data-bayar-pinjaman=\"{pid}\"]').click()")
    page.wait_for_timeout(200)
    page.fill("#ba_pokok", "3500000")
    page.fill("#ba_bunga", "0")
    dialogs.clear()
    page.evaluate("document.querySelector('#bayarAngsuranForm button[type=submit]').click()")
    page.wait_for_timeout(400)
    assert any("LEBIH BESAR" in d for d in dialogs), f"harus ada konfirmasi kelebihan bayar: {dialogs}"
    assert page.evaluate(f"pinjamanSisa(state.pinjamanBank.find(x=>x.id==='{pid}'))") == 0, "sisa jadi 0 (lunas)"
    badge = page.evaluate(f"document.querySelector('#pb_table').textContent")
    assert "Lunas" in badge, "badge Lunas tampil"
    assert page.evaluate(f"!document.querySelector('[data-bayar-pinjaman=\"{pid}\"]')"), "tombol bayar hilang setelah lunas"
    print("Skenario 4 (pinjaman lama tanpa pencairan; konfirmasi kelebihan; lunas) OK")

    # ===== 5. Hapus pinjaman: kas tetap, neraca bersih =====
    n_txn = page.evaluate("state.kasUsaha.transactions.length")
    page.evaluate(f"document.querySelector('[data-delete-pinjaman=\"{pid}\"]').click()")
    page.wait_for_timeout(300)
    assert page.evaluate("state.pinjamanBank.length") == 1, "pinjaman BCA terhapus"
    assert page.evaluate("state.kasUsaha.transactions.length") == n_txn, "transaksi kas TIDAK ikut terhapus"
    print("Skenario 5 (hapus pinjaman: riwayat kas tetap) OK")

    js_errors = [e for e in errors if "favicon" not in e and "Failed to load resource" not in e]
    assert not js_errors, f"Error JS: {js_errors}"
    print()
    print("SEMUA SKENARIO PASS (5 skenario)")
    browser.close()
