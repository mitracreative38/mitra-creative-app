from playwright.sync_api import sync_playwright

# Permintaan Owner 19/12: "semua yang berhubungan dengan akuntansi harus
# selaras". Prive Owner & pembelian aset tetap tadinya terhitung BEBAN di Laba
# Rugi, sehingga laba di Laporan, KPI, Dashboard & SPT jauh lebih kecil dari
# sebenarnya, sementara Neraca tidak menampilkan asetnya. Yang diuji:
# 1. Laba Rugi mengecualikan Prive/Gaji Owner, Pembelian Aset Tetap, Angsuran
#    Pokok; ketiganya tampil di panel "Uang Keluar yang Bukan Beban Usaha".
# 2. Saldo kas tetap berkurang oleh ketiganya (uangnya memang keluar).
# 3. Neraca seimbang: setelah aset didaftarkan, Total Aset naik sebesar nilai
#    asetnya dan Pemeriksaan Integrasi berhenti memperingatkan.
# 4. Pemeriksaan Integrasi menandai pembelian aset yang belum didaftarkan dan
#    kategori Kas yang tidak baku.
# 5. Prive dari Kas Pribadi -> pasangan di Kas Perusahaan berkategori prive
#    (bukan "Biaya Lain-lain"), dan tampil di ringkasan SPT pribadi.
# 6. Anggaran biaya / utang usaha tidak menawarkan kategori prive & aset.

SEED = """
() => {
  state.periodeTerkunci = '';
  state.kasUsaha.saldoAwal = 0;
  state.asetTetap = [];
  state.kasUsaha.transactions = [
    { id: 's-p', tipe: 'Masuk', status: 'lunas', tanggal: '2026-03-01', jumlah: 100000000, kategori: 'Pendapatan Jasa', keterangan: 'termin' },
    { id: 's-b', tipe: 'Keluar', status: 'lunas', tanggal: '2026-03-02', jumlah: 30000000, kategori: 'Biaya Bahan', keterangan: 'bahan' },
    { id: 's-pv', tipe: 'Keluar', status: 'lunas', tanggal: '2026-03-03', jumlah: 10000000, kategori: 'Prive/Gaji Owner', keterangan: 'emas' },
    { id: 's-as', tipe: 'Keluar', status: 'lunas', tanggal: '2026-03-04', jumlah: 50000000, kategori: 'Pembelian Aset Tetap', keterangan: 'L300' },
    { id: 's-ap', tipe: 'Keluar', status: 'lunas', tanggal: '2026-03-05', jumlah: 5000000, kategori: 'Angsuran Pokok Pinjaman', keterangan: 'KUM' },
    { id: 's-x', tipe: 'Keluar', status: 'lunas', tanggal: '2026-03-06', jumlah: 1000000, kategori: 'tempat usaha', keterangan: 'kategori ketik sendiri' }
  ];
  saveState();
}
"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.on("dialog", lambda d: d.accept())
    page.goto("http://localhost:8937/index.html")
    page.wait_for_timeout(1200)
    page.evaluate(SEED)

    # --- 1 & 2: Laba Rugi vs saldo kas ---
    lr = page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31')")
    # pendapatan 100 - bahan 30 - kategori tak baku 1 = 69 jt
    assert lr["pendapatan"] == 100000000, lr
    assert lr["beban"] == 31000000, f"beban tidak boleh memuat prive/aset/angsuran pokok: {lr}"
    assert lr["labaBersih"] == 69000000, lr
    saldo = page.evaluate("kasSummary('kasUsaha').saldoAkhir")
    assert saldo == 100000000 - 30000000 - 10000000 - 50000000 - 5000000 - 1000000, f"saldo kas tetap berkurang semua: {saldo}"
    page.evaluate("""() => {
      showPage('laporan');
      document.getElementById('lr_mulai').value = '2026-01-01';
      document.getElementById('lr_selesai').value = '2026-12-31';
      renderLabaRugi();
    }""")
    teks = page.evaluate("[document.getElementById('lr_prive').textContent, document.getElementById('lr_pembelianAset').textContent, document.getElementById('lr_angsuranPokok').textContent]")
    assert teks == ["Rp 10.000.000", "Rp 50.000.000", "Rp 5.000.000"], teks
    assert page.evaluate("document.getElementById('lr_labaBersih').textContent") == "Rp 69.000.000"
    print("Skenario 1+2 (Laba Rugi tanpa prive/aset/angsuran; saldo kas tetap berkurang; panel info tampil) OK")

    # --- 4: Pemeriksaan Integrasi ---
    tem = page.evaluate("computePemeriksaanIntegrasi().map(t => t.judul)")
    assert any("belum didaftarkan di Aset Tetap" in j for j in tem), tem
    assert any("kategori tidak baku" in j for j in tem), tem
    print("Skenario 4 (Pemeriksaan: aset belum didaftarkan & kategori tak baku terdeteksi) OK")

    # --- 3: Neraca setelah aset didaftarkan ---
    nr0 = page.evaluate("computeNeraca('2026-12-31')")
    page.evaluate("""() => {
      state.asetTetap.push({ id: 'a-l300', nama: 'L300', kategori: 'Kendaraan', tanggalBeli: '2026-03-04',
        hargaBeli: 50000000, nilaiResidu: 0, umurTahun: 8, status: 'aktif' });
      saveState();
    }""")
    nr1 = page.evaluate("computeNeraca('2026-12-31')")
    assert nr0["saldoKas"] == nr1["saldoKas"] == saldo
    naik = nr1["totalAset"] - nr0["totalAset"]
    # 9 bulan penuh penyusutan garis lurus 8 th: 50jt/96 * 9
    assert abs(naik - (50000000 - 50000000 / 96 * 9)) < 1, f"aset naik sebesar nilai buku L300: {naik}"
    assert nr1["modalPemilik"] == nr1["totalAset"] - nr1["totalKewajiban"], "Neraca seimbang"
    tem = page.evaluate("computePemeriksaanIntegrasi().map(t => t.judul)")
    assert not any("belum didaftarkan di Aset Tetap" in j for j in tem), tem
    print("Skenario 3 (Neraca: aset masuk setelah didaftarkan, peringatan hilang, tetap seimbang) OK")

    # --- 5: Prive dari Kas Pribadi + SPT ---
    kat = page.evaluate("buatTxnUsahaDariPribadi({ id: 'kp1', tanggal: '2026-04-01', jumlah: 2000000, keterangan: 'tarik' }).kategori")
    assert kat == "Prive/Gaji Owner", kat
    page.evaluate("() => { showPage('laporan'); document.getElementById('spt_tahun') && (document.getElementById('spt_tahun').value = '2026'); renderPajakSpt(); }")
    spt = page.evaluate("document.getElementById('spt_pribadiRows').textContent")
    assert "Prive diambil dari Kas Perusahaan 2026" in spt and "10.000.000" in spt, spt
    print("Skenario 5 (prive Kas Pribadi berkategori prive; tampil di SPT pribadi) OK")

    # --- 6: Kategori biaya untuk anggaran/utang ---
    kb = page.evaluate("KATEGORI_BIAYA")
    assert "Prive/Gaji Owner" not in kb and "Pembelian Aset Tetap" not in kb, kb
    assert "Prive/Gaji Owner" in page.evaluate("KATEGORI_USAHA"), "prive harus bisa dipilih di Kas Perusahaan"
    print("Skenario 6 (anggaran/utang tidak menawarkan prive & aset; Kas Perusahaan menawarkan) OK")

    # --- 7: Termin Diterima proyek ikut invoice "Dibayar" hasil impor bank, tanpa dobel ---
    hasil = page.evaluate("""() => {
      const p = { id: 'pt1', nama: 'Proyek Termin', tipe: 'kontrak', nilaiKontrak: 100000000, invoices: [
        { id: 'i1', nomor: 'INV-1', status: 'dibayar', kasManualOk: true, jumlah: 30000000 },   // masuk lewat impor bank (tanpa proyek)
        { id: 'i2', nomor: 'INV-2', status: 'dibayar', kasManualOk: true, jumlah: 20000000 },   // sudah dicatat manual di Kas proyek
        { id: 'i3', nomor: 'INV-3', status: 'dibayar', jumlah: 15000000 },                      // tercatat lewat tombol Catat ke Kas
        { id: 'i4', nomor: 'INV-4', status: 'terkirim', jumlah: 25000000 }                      // belum dibayar -> piutang
      ] };
      state.proyek.push(p);
      state.kasUsaha.transactions.push(
        { id: 'kt2', tanggal: '2026-05-01', tipe: 'Masuk', kategori: 'Pendapatan Jasa', jumlah: 20000000, proyekId: 'pt1', status: 'lunas' },
        { id: 'kt3', tanggal: '2026-06-01', tipe: 'Masuk', kategori: 'Pendapatan Jasa', jumlah: 15000000, proyekId: 'pt1', sumberInvoiceId: 'i3', status: 'lunas' });
      const c = projectCalc(p);
      const piutangInv = daftarPiutang(null).filter(x => x.keterangan.includes('INV-')).map(x => x.jumlah);
      return { diterima: c.terminDiterima, piutang: c.terminPiutang, piutangInv, margin: c.margin };
    }""")
    assert hasil["diterima"] == 65000000, hasil   # 30 (impor) + 20 (manual) + 15 (Catat ke Kas), tidak dobel
    assert hasil["piutang"] == 0 and hasil["piutangInv"] == [25000000], hasil
    print("Skenario 7 (Termin Diterima proyek selaras dengan invoice Dibayar hasil impor bank, tanpa dobel) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_akuntansi_selaras")
