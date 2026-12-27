from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-27): "buku besar di aplikasi itu yang mana?
# apakah sudah ada atau belum?" -> belum ada; dibuat sub-tab Laporan
# Keuangan > Buku Besar (disusun otomatis dari Kas Perusahaan, double entry).
# Diuji:
# 1. Saldo akhir akun Kas & Bank = saldo kas aplikasi (kasSummary).
# 2. Neraca saldo seimbang (total debit = total kredit).
# 3. Akun pendapatan / beban selaras dengan transaksi; status pending /
#    menunggu persetujuan tidak ikut; akun laba rugi mulai nol tiap tahun.
# 4. Saldo berjalan, pencarian, klik akun di neraca saldo.
# 5. Cetak & Excel (berdiri sendiri + ikut di Excel Laporan Keuangan).

SEED = """() => {
  state.kasUsaha.transactions = [];
  state.kasUsaha.saldoAwal = 50000000;
  state.periodeTerkunci = '';
  const t = (id, tanggal, tipe, kategori, jumlah, extra) => Object.assign({ id, tanggal, tipe, kategori, jumlah, status: 'lunas', keterangan: 'ket ' + id }, extra || {});
  state.kasUsaha.transactions.push(
    t('x0', '2025-11-10', 'Masuk', 'Pendapatan Jasa', 40000000),
    t('x1', '2025-12-10', 'Keluar', 'Biaya Bahan', 15000000),
    t('a1', '2026-02-10', 'Masuk', 'Pendapatan Jasa', 300000000, { keterangan: 'Termin KLA Computer' }),
    t('a2', '2026-03-12', 'Masuk', 'Pencairan Pinjaman Bank', 100000000),
    t('a3', '2026-04-01', 'Masuk', 'Pendapatan Jasa', 9000000, { status: 'pending' }),
    t('a4', '2026-05-01', 'Masuk', 'Setoran Modal Owner (Bukan Pendapatan)', 22000000),
    t('b1', '2026-02-12', 'Keluar', 'Biaya Bahan', 120000000, { keterangan: 'Semen & besi' }),
    t('b2', '2026-03-15', 'Keluar', 'Biaya Upah/Tenaga', 60000000),
    t('b3', '2026-04-15', 'Keluar', 'Angsuran Pokok Pinjaman', 10000000),
    t('b4', '2026-04-15', 'Keluar', 'Beban Bunga Pinjaman', 2000000),
    t('b5', '2026-06-01', 'Keluar', 'Prive/Gaji Owner', 30000000),
    t('b6', '2026-07-01', 'Keluar', 'Pembelian Aset Tetap', 80000000),
    t('b7', '2026-08-01', 'Keluar', 'Biaya Operasional', 777, { status: 'menunggu_persetujuan' }),
    t('b8', '2026-09-01', 'Keluar', 'Beban Luar Biasa (Musibah/Kecelakaan)', 11000000)
  );
  // pj1: cair 2025 di luar Kas Perusahaan -> saldo pembukaan utang.
  // pj2: pencairannya = transaksi a2 (cocok nominal & tanggal) -> tidak dihitung dua kali.
  state.pinjamanBank = [
    { id: 'pj1', nama: 'KUR Mandiri', tanggal: '2025-06-01', pokok: 150000000, angsuranPokok: 2500000, bungaBulan: 500000, tenorBulan: 60 },
    { id: 'pj2', nama: 'Leasing', tanggal: '2026-03-10', pokok: 100000000, angsuranPokok: 2000000, bungaBulan: 300000, tenorBulan: 48 }
  ];
  saveState();
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.on("dialog", lambda d: d.accept())
    page.goto("http://localhost:8944/index.html")
    page.wait_for_timeout(1200)
    page.evaluate("window.print = () => document.body.classList.remove('printing-quote')")
    page.evaluate(SEED)

    page.evaluate("() => { showPage('laporan'); showSubtab('lk', 'bukubesar'); document.getElementById('bb_mulai').value = '2026-01-01'; document.getElementById('bb_selesai').value = '2026-12-31'; renderBukuBesar(); }")
    page.wait_for_timeout(200)
    assert page.is_visible("#lk_bukubesarPanel"), "sub-tab Buku Besar tampil"

    # --- 1. kas & bank = saldo kas aplikasi ---
    kas = page.evaluate("computeBukuBesarAkun(BB_AKUN_KAS, '2026-01-01', '2026-12-31')")
    saldo_app = page.evaluate("kasSummary('kasUsaha').saldoAkhir")
    assert kas["saldoAwal"] == 50000000 + 40000000 - 15000000, kas["saldoAwal"]
    assert kas["saldoAkhir"] == saldo_app, (kas["saldoAkhir"], saldo_app)
    print("Skenario 1 (saldo Kas & Bank = saldo kas aplikasi, saldo awal ikut tahun lalu) OK")

    # --- 2. neraca saldo seimbang ---
    ns = page.evaluate("(() => { const r = computeNeracaSaldo('2026-01-01', '2026-12-31'); return { seimbang: r.seimbang, d: r.totalDebit, k: r.totalKredit, rows: r.rows.map(x => [x.akun.kode, x.akun.nama, x.saldoAwal, x.debit, x.kredit, x.saldoAkhir]) }; })()")
    assert ns["seimbang"] and ns["d"] == ns["k"], ns
    akun = {r[0] + " " + r[1]: r for r in ns["rows"]}
    modal_awal = akun["3-001 Modal Awal / Saldo Pembukaan"]
    assert modal_awal[2] == 50000000 - 150000000, modal_awal  # saldo awal kas - pinjaman lama
    laba_ditahan = akun["3-301 Laba Ditahan (tahun-tahun lalu, setelah prive)"]
    assert laba_ditahan[2] == 40000000 - 15000000, laba_ditahan
    print("Skenario 2 (neraca saldo seimbang; modal awal & laba ditahan) OK")

    # --- 3. akun-akun ---
    pj = akun["4-101 Pendapatan Jasa"]
    assert pj[2] == 0 and pj[4] == 300000000 and pj[5] == 300000000, pj  # tahun lalu ditutup, pending tidak ikut
    assert akun["5-101 Beban Bahan / Material"][5] == 120000000
    utang = akun["2-101 Utang Pinjaman Bank"]
    assert utang[2] == 150000000 and utang[4] == 100000000 and utang[3] == 10000000 and utang[5] == 240000000, utang
    assert page.evaluate("document.getElementById('bb_peringatan').style.display") == "none"
    # tanpa data pinjaman & tanpa pencairan: utang minus -> ada peringatan
    warn = page.evaluate("""() => { const simpanP = state.pinjamanBank, simpanT = state.kasUsaha.transactions;
      state.pinjamanBank = []; state.kasUsaha.transactions = simpanT.filter(t => t.id !== 'a2');
      const r = computeNeracaSaldo('2026-01-01', '2026-12-31');
      state.pinjamanBank = simpanP; state.kasUsaha.transactions = simpanT; return [r.seimbang, r.peringatan.join(' ')]; }""")
    assert warn[0] and "menu Pinjaman Bank" in warn[1], warn
    assert akun["7-101 Beban Bunga Pinjaman"][5] == 2000000
    assert akun["3-101 Modal Disetor Owner"][5] == 22000000
    assert akun["3-201 Prive Owner"][5] == 30000000
    assert akun["1-201 Aset Tetap (harga perolehan)"][5] == 80000000
    assert akun["7-201 Beban Luar Biasa (Musibah)"][5] == 11000000
    assert not any(r[3] == 777 for r in ns["rows"]), "menunggu persetujuan tidak ikut"
    print("Skenario 3 (akun pendapatan, beban, utang, modal, prive, aset benar) OK")

    # --- 4. tampilan: saldo berjalan, cari, klik akun ---
    rows = page.locator("#bb_table tbody tr")
    assert rows.count() == 1 + 10 + 1, rows.count()  # saldo awal + 10 mutasi kas 2026 + total
    page.fill("#bb_cari", "KLA")
    assert page.locator("#bb_table tbody tr").count() == 3
    assert "Rp 75.000.000" in page.locator("#bb_table tbody tr").nth(0).inner_text()
    page.fill("#bb_cari", "")
    page.click("#bb_neracaSaldoTable a:has-text('Beban Bahan')")
    page.wait_for_timeout(300)
    assert "Beban Bahan" in page.inner_text("#bb_judul")
    assert "Semen & besi" in page.inner_text("#bb_table")
    assert "Seimbang" in page.inner_text("#bb_neracaSaldoTable")
    print("Skenario 4 (saldo berjalan, pencarian, klik akun di neraca saldo) OK")

    # --- 5. cetak & excel ---
    page.click("#bb_printBtn")
    page.wait_for_timeout(300)
    cetak = page.inner_text("#printArea")
    assert "BUKU BESAR" in cetak and "Neraca Saldo" in cetak and "Seimbang" in cetak and "Utang Pinjaman Bank" in cetak
    # CDN XLSX tidak tersedia di sandbox tes: pakai tiruan minimal yang mencatat sheet & nama file.
    page.evaluate("""() => { window.__xl = []; window.XLSX = { utils: {
        book_new: () => ({ SheetNames: [], Sheets: {} }),
        json_to_sheet: rows => ({ rows }), aoa_to_sheet: rows => ({ rows }),
        book_append_sheet: (wb, ws, nama) => { wb.SheetNames.push(nama); wb.Sheets[nama] = ws; } },
      writeFile: (wb, nama) => window.__xl.push({ nama, sheets: wb.SheetNames, wb }) }; }""")
    page.click("#bb_excelBtn")
    xl = page.evaluate("window.__xl[0]")
    assert xl["nama"] == "buku-besar-2026-01-01_2026-12-31.xlsx" and xl["sheets"] == ["Neraca Saldo", "Buku Besar"], xl["nama"]
    ns_rows = xl["wb"]["Sheets"]["Neraca Saldo"]["rows"]
    assert ns_rows[-2]["Akun"] == "TOTAL MUTASI" and ns_rows[-2]["Debit"] == ns["d"] == ns_rows[-2]["Kredit"]
    assert ns_rows[-1]["Saldo Akhir"] == "Seimbang" and ns_rows[-1]["Debit"] == ns_rows[-1]["Kredit"] > 0
    bb_rows = xl["wb"]["Sheets"]["Buku Besar"]["rows"]
    assert any(r["Keterangan"] == "Semen & besi" and r["Debit"] == 120000000 for r in bb_rows)
    page.evaluate("() => { showSubtab('lk', 'labarugi'); document.getElementById('lr_mulai').value = '2026-01-01'; document.getElementById('lr_selesai').value = '2026-12-31'; }")
    page.click("#lk_exportExcelBtn")
    lk = page.evaluate("window.__xl[window.__xl.length - 1]")
    assert lk["nama"].startswith("laporan-keuangan-") and "Neraca Saldo" in lk["sheets"] and "Buku Besar" in lk["sheets"], lk["sheets"]
    print("Skenario 5 (cetak & Excel buku besar) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_buku_besar")
