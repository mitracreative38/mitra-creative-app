from playwright.sync_api import sync_playwright

# Owner (2026-12-25): klien selain KLA ditagih atas nama PRIBADI (bukan CV);
# bukti potong klien ada yang memakai NPWP pribadi, ada yang NPWP CV; klien
# memotong PPh hanya dari nilai jasa. Diuji:
# 1. Penentuan "Pajak atas nama": pilihan transaksi > aturan klien >
#    rekening penerima (Giro CV / pribadi) > bawaan; setoran PPh bawaan CV.
# 2. PPh Final pribadi: omzet kumulatif s.d. Rp 500 jt/tahun bebas, lebihnya 0,5%.
# 3. Aturan klien lewat UI (tambah, prioritas, hapus) + tersimpan ke
#    pengaturan_pajak (company_profile) & bawaan bisa diganti.
# 4. Ubah per transaksi dari tabel rincian + form transaksi -> wp_pajak.
# 5. Setoran 💸 pribadi masuk kolom pribadi, bukan CV.
# 6. Catat bukti potong: omzet bruto naik, PPh dianggap dibayar, saldo kas tetap.
# 7. Laba Rugi cakupan CV / Pribadi: pendapatan sesuai pembagian, biaya
#    bersama proporsional; CV + Pribadi = gabungan.
# 8. Cetak & CSV Rekap Pajak memuat bagian CV dan Pribadi.

SEED = """() => {
  state.periodeTerkunci = '';
  state.pengaturanPajak = {};
  state.kasUsaha.saldoAwal = 0;
  const t = (id, tanggal, tipe, kategori, jumlah, ket, catatan, extra) => ({ id, tanggal, tipe, kategori, jumlah, status: 'lunas', keterangan: ket, catatan: catatan || '', extra: extra || '' });
  state.kasUsaha.transactions = [
    t('k1', '2026-01-10', 'Masuk', 'Pendapatan Jasa', 400000000, 'TERMIN 1 KLA TEKNOLOGI', 'BCA Giro CV · impor e-statement'),
    t('p1', '2026-01-15', 'Masuk', 'Pendapatan Jasa', 300000000, 'Transfer BI Fast Dari BCA GADAI SAKTI JA', 'Mandiri pribadi (pembayaran klien) · impor e-statement'),
    t('p2', '2026-02-15', 'Masuk', 'Pendapatan Jasa', 300000000, 'Transfer antar Mandiri DARI NUSANTARA SAKTI PT', 'Mandiri pribadi (pembayaran klien) · impor e-statement'),
    t('p3', '2026-03-15', 'Masuk', 'Pendapatan Jasa', 100000000, 'Transfer BI Fast Dari BCA BINTANG TOEDJOE', 'BCA pribadi (pembayaran klien) · impor e-statement'),
    t('m1', '2026-03-20', 'Masuk', 'Pendapatan Jasa', 50000000, 'Pelunasan manual', ''),
    t('b1', '2026-02-01', 'Keluar', 'Biaya Bahan', 230000000, 'Material', 'Mandiri pribadi · impor e-statement'),
    t('x1', '2026-02-14', 'Keluar', 'Pajak PPh Final', 2000000, 'Setor PPh masa Jan', 'Mandiri pribadi · impor e-statement'),
  ];
  state.kasUsaha.transactions.find(x => x.id === 'x1').pajakMasa = '2026-01';
  state.asetTetap = []; state.pinjamanBank = []; state.utangUsaha = [];
  saveState();
}"""

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/opt/pw-browsers/chromium")
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(f"PAGEERROR: {exc}"))
    page.on("dialog", lambda d: d.accept(d.default_value or None) if d.type == "prompt" else d.accept())
    page.goto("http://localhost:8944/index.html")
    page.wait_for_timeout(1200)
    page.evaluate("window.print = () => document.body.classList.remove('printing-quote')")
    page.evaluate(SEED)
    wp = lambda i: page.evaluate(f"wpPajakTxn(state.kasUsaha.transactions.find(x => x.id === '{i}'))")

    # --- 1. penentuan atas nama ---
    assert wp("k1") == "cv" and wp("p1") == "pribadi" and wp("p3") == "pribadi" and wp("m1") == "cv", "rekening & bawaan"
    assert wp("x1") == "cv", "setoran PPh bawaan CV walau dibayar dari rekening pribadi"
    page.evaluate("() => { state.pengaturanPajak.bawaanWp = 'pribadi'; }")
    assert wp("m1") == "pribadi" and wp("k1") == "cv"
    page.evaluate("() => { state.pengaturanPajak.bawaanWp = 'cv'; state.pengaturanPajak.aturanWp = [{ kata: 'nusantara sakti', wp: 'cv' }]; }")
    assert wp("p2") == "cv", "aturan klien menang atas rekening"
    page.evaluate("() => { state.kasUsaha.transactions.find(x => x.id === 'p2').wpPajak = 'pribadi'; }")
    assert wp("p2") == "pribadi", "pilihan transaksi menang atas aturan"
    page.evaluate("() => { delete state.kasUsaha.transactions.find(x => x.id === 'p2').wpPajak; state.pengaturanPajak.aturanWp = []; }")
    print("Skenario 1 (urutan penentuan CV/Pribadi) OK")

    # --- 2. PPh pribadi dengan batas Rp 500 jt ---
    rp = page.evaluate("computeRekapPphTahun('2026', 'pribadi')")
    b = rp["bulanList"]
    assert b[0]["omzet"] == 300000000 and b[0]["terutang"] == 0
    assert b[1]["kenaPajak"] == 100000000 and b[1]["terutang"] == 500000, b[1]
    assert b[2]["kenaPajak"] == 100000000 and b[2]["terutang"] == 500000, b[2]
    # setoran hasil impor bank tanpa penanda masa -> masa = bulan sebelum tanggal bayar
    page.evaluate("() => state.kasUsaha.transactions.push({ id: 'x2', tanggal: '2026-03-10', tipe: 'Keluar', kategori: 'Pajak PPh Final', jumlah: 1000, status: 'lunas', keterangan: 'Setor pajak via MPN billing 0419', catatan: 'Mandiri' })")
    assert page.evaluate("pphFinalDisetorMasa('2026-02', 'cv')") == 1000 and page.evaluate("masaSetoranPph({ tanggal: '2026-01-05' })") == "2025-12"
    page.evaluate("() => { state.kasUsaha.transactions = state.kasUsaha.transactions.filter(x => x.id !== 'x2'); }")
    rc = page.evaluate("computeRekapPphTahun('2026', 'cv')")
    assert rc["totalOmzet"] == 450000000 and rc["totalTerutang"] == 2250000 and rc["totalDisetor"] == 2000000, rc
    gab = page.evaluate("omzetPphFinalPeriode('2026-01-01', '2026-12-31')")
    assert gab["terutangCv"] == 2250000 and gab["terutangPribadi"] == 1000000 and gab["omzet"] == 1150000000, gab
    print("Skenario 2 (PPh pribadi: omzet s.d. Rp 500 jt bebas, CV 0,5% penuh) OK")

    # --- 3. aturan lewat UI ---
    page.evaluate("() => { showPage('laporan'); showSubtab('lk', 'pajak'); document.getElementById('spt_tahun').value = '2026'; renderPajakSpt(); }")
    page.wait_for_timeout(200)
    page.fill("#spt_aturanKata", "Gadai Sakti")
    page.select_option("#spt_aturanWp", "cv")
    page.click("#spt_aturanTambah")
    page.fill("#spt_aturanKata", "KLA")
    page.select_option("#spt_aturanWp", "pribadi")
    page.click("#spt_aturanTambah")
    assert page.evaluate("state.pengaturanPajak.aturanWp.map(a => a.kata + ':' + a.wp).join(',')") == "KLA:pribadi,Gadai Sakti:cv"
    assert wp("k1") == "pribadi" and wp("p1") == "cv"
    teks = page.evaluate("document.querySelector('#spt_aturanTable tbody').textContent")
    assert "Gadai Sakti" in teks and "Rp 300.000.000" in teks and "Rp 400.000.000" in teks, teks
    page.click("[data-aturan-naik='1']")
    assert page.evaluate("state.pengaturanPajak.aturanWp[0].kata") == "Gadai Sakti"
    page.click("[data-aturan-hapus='1']")  # hapus KLA
    assert page.evaluate("state.pengaturanPajak.aturanWp.length") == 1 and wp("k1") == "cv"
    row = page.evaluate("companyProfileToRow()")
    assert row["pengaturan_pajak"]["aturanWp"][0]["kata"] == "Gadai Sakti", row
    ringkas = page.evaluate("document.getElementById('spt_pembagianRows').textContent")
    assert "Rp 750.000.000" in ringkas and "Rp 400.000.000" in ringkas, ringkas  # CV: k1+p1+m1, pribadi: p2+p3
    page.select_option("#spt_bawaanWp", "pribadi")
    assert page.evaluate("state.pengaturanPajak.bawaanWp") == "pribadi" and wp("m1") == "pribadi"
    page.select_option("#spt_bawaanWp", "cv")
    print("Skenario 3 (aturan klien via UI, prioritas, hapus, tersimpan ke profil) OK")

    # --- 4. ubah per transaksi ---
    page.evaluate("() => document.querySelector('#spt_rincianTable').closest('details').open = true")
    page.select_option("[data-wp-txn='p3']", "cv")
    t = page.evaluate("state.kasUsaha.transactions.find(x => x.id === 'p3')")
    assert t["wpPajak"] == "cv" and page.evaluate("kasUsahaTxnToRow(state.kasUsaha.transactions.find(x => x.id === 'p3')).wp_pajak") == "cv"
    page.select_option("[data-wp-txn='p3']", "")
    assert page.evaluate("kasUsahaTxnToRow(state.kasUsaha.transactions.find(x => x.id === 'p3')).wp_pajak") is None, "reset dikirim null"
    assert wp("p3") == "pribadi"
    # form transaksi
    page.evaluate("() => { showPage('kasUsaha'); openTxnModal('kasUsaha', state.kasUsaha.transactions.find(x => x.id === 'm1')); }")
    assert page.is_visible("#txn_wpPajak")
    page.select_option("#txn_wpPajak", "pribadi")
    page.click("#txnForm button[type=submit]")
    page.wait_for_timeout(200)
    assert wp("m1") == "pribadi" and page.evaluate("state.kasUsaha.transactions.find(x => x.id === 'm1').wpPajak") == "pribadi"
    print("Skenario 4 (ubah per transaksi: tabel rincian & form transaksi) OK")

    # --- 5. setoran pribadi ---
    page.evaluate("() => { state.pengaturanPajak.aturanWp = []; showPage('laporan'); showSubtab('lk', 'pajak'); document.getElementById('spt_tahun').value = '2026'; renderPajakSpt(); }")
    sebelum_cv = page.evaluate("computeRekapPphTahun('2026', 'cv').totalDisetor")
    belum = page.evaluate("pphFinalBelumSetorMasa('2026-02', 'pribadi')")
    assert belum > 0
    page.click("#spt_pribadiBulanTable [data-setor-pph='2026-02']")
    page.wait_for_timeout(200)
    assert page.evaluate("computeRekapPphTahun('2026', 'pribadi').bulanList[1].disetor") == belum
    assert page.evaluate("computeRekapPphTahun('2026', 'cv').totalDisetor") == sebelum_cv, "setoran pribadi tidak masuk CV"
    print("Skenario 5 (setoran PPh pribadi tercatat di kolom pribadi) OK")

    # --- 6. bukti potong ---
    saldo0 = page.evaluate("kasSummary('kasUsaha').saldoAkhir")
    omzet0 = page.evaluate("computeRekapPphTahun('2026', 'cv').totalOmzet")
    setor0 = page.evaluate("computeRekapPphTahun('2026', 'cv').bulanList[2].disetor")
    page.click("#spt_buktiPotongBtn")
    page.fill("#bp_tanggal", "2026-03-25")
    page.fill("#bp_masa", "2026-03")
    page.fill("#bp_klien", "PT Gadai Sakti")
    page.fill("#bp_nomor", "BP-001")
    page.select_option("#bp_wp", "cv")
    page.fill("#bp_jumlah", "150000")
    page.click("#buktiPotongForm button[type=submit]")
    page.wait_for_timeout(200)
    assert page.evaluate("kasSummary('kasUsaha').saldoAkhir") == saldo0, "saldo kas tidak berubah"
    assert page.evaluate("computeRekapPphTahun('2026', 'cv').totalOmzet") == omzet0 + 150000
    assert page.evaluate("computeRekapPphTahun('2026', 'cv').bulanList[2].disetor") == setor0 + 150000
    bp = page.evaluate("state.kasUsaha.transactions.filter(x => (x.catatan || '').startsWith('bukti-potong:'))")
    assert len(bp) == 2 and all(x["wpPajak"] == "cv" for x in bp) and "BP-001" in bp[0]["keterangan"]
    print("Skenario 6 (bukti potong: omzet bruto, PPh terhitung dibayar, saldo tetap) OK")

    # --- 6b. bukti potong PPh Pasal 23 (tidak final) & cegah catat dobel ---
    setor_okt = page.evaluate("computeRekapPphTahun('2026', 'cv').bulanList[9].disetor")
    omzet1 = page.evaluate("computeRekapPphTahun('2026', 'cv').totalOmzet")
    page.click("#spt_buktiPotongBtn")
    assert page.input_value("#bp_jenis") == "final", "jenis bawaan PPh Final"
    page.fill("#bp_tanggal", "2026-10-30")
    page.fill("#bp_masa", "2026-10")
    page.fill("#bp_klien", "PT Klien Besar")
    page.fill("#bp_nomor", "260811FP8")
    page.select_option("#bp_wp", "cv")
    page.select_option("#bp_jenis", "pph23")
    page.fill("#bp_jumlah", "89107")
    page.fill("#bp_dpp", "4455360")
    page.click("#buktiPotongForm button[type=submit]")
    page.wait_for_timeout(200)
    assert page.evaluate("computeRekapPphTahun('2026', 'cv').bulanList[9].disetor") == setor_okt, "PPh 23 tidak mengurangi PPh Final"
    assert page.evaluate("computeRekapPphTahun('2026', 'cv').totalOmzet") == omzet1 + 89107, "omzet tetap bruto"
    assert page.evaluate("pph23DipotongTahun('2026', 'cv').total") == 89107
    k23 = page.evaluate("state.kasUsaha.transactions.find(x => x.kategori === KATEGORI_PPH23_DIPOTONG)")
    assert k23["pajakMasa"] == "2026-10" and k23["keterangan"].startswith("PPh 23 dipotong PT Klien Besar — bukti potong 260811FP8")
    # nomor sama tidak tercatat dua kali
    n0 = page.evaluate("state.kasUsaha.transactions.length")
    page.click("#spt_buktiPotongBtn")
    page.fill("#bp_tanggal", "2026-10-30"); page.fill("#bp_masa", "2026-10"); page.fill("#bp_klien", "PT Klien Besar")
    page.fill("#bp_nomor", "260811FP8"); page.select_option("#bp_jenis", "pph23"); page.fill("#bp_jumlah", "89107")
    page.click("#buktiPotongForm button[type=submit]")
    page.wait_for_timeout(200)
    assert page.evaluate("state.kasUsaha.transactions.length") == n0, "bukti potong dobel ditolak"
    page.evaluate("closeModals()")
    page.evaluate("() => { showPage('laporan'); showSubtab('lk', 'pajak'); renderPajakSpt(); }")
    assert "PPh Pasal 23 dipotong klien" in page.inner_text("#spt_badanRows")
    assert "membetulkan bukti potong" in page.inner_text("#spt_badanPanduan")
    rr = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'tarif_umum', true, 'cv')")
    assert rr["pph23Dipotong"] == 89107
    b23 = [b for b in rr["baris"] if b["label"].startswith("PPh Pasal 23")]
    assert b23 and b23[0]["positif"] == 89107, b23
    ns = page.evaluate("computeNeracaSaldo('2026-01-01', '2026-12-31')")
    assert any(r["akun"]["kode"] == "6-106" and r["saldoAkhir"] == 89107 for r in ns["rows"]) and ns["seimbang"]
    assert "PPh Pasal 23 dipotong klien" in page.evaluate("buildRekapPajakTahunanPrintHtml('2026')")
    print("Skenario 6b (bukti potong PPh 23: omzet bruto, tidak mengurangi PPh Final, anti dobel, LR/buku besar/SPT) OK")

    # --- 7. laba rugi per cakupan ---
    g = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final', true, 'gabungan')")
    c = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final', true, 'cv')")
    q = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final', true, 'pribadi')")
    assert g["labaBasisKas"] == page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31').labaBersih")
    assert c["pendapatanUsaha"] + q["pendapatanUsaha"] == g["pendapatanUsaha"]
    assert abs(c["porsi"] - c["pendapatanUsaha"] / g["pendapatanUsaha"]) < 1e-9
    assert abs(c["bebanPokok"] - round(230000000 * c["porsi"])) <= 1
    assert abs(c["labaBasisKas"] + q["labaBasisKas"] - g["labaBasisKas"]) <= 3, (c["labaBasisKas"], q["labaBasisKas"], g["labaBasisKas"])
    page.evaluate("() => { showPage('laporan'); showSubtab('lk', 'labarugi'); document.getElementById('lr_mulai').value = '2026-01-01'; document.getElementById('lr_selesai').value = '2026-12-31'; }")
    page.select_option("#lr_cakupan", "cv")
    assert "CV Mitra Creative" in page.evaluate("document.getElementById('lr_rinciJudul').textContent")
    assert "Porsi omzet CV" in page.evaluate("document.getElementById('lr_pajakInfo').textContent")
    page.click("#lk_printBtn")
    page.wait_for_timeout(200)
    assert "biaya bersama dialokasikan" in page.evaluate("document.getElementById('printArea').textContent")
    page.select_option("#lr_cakupan", "gabungan")
    print("Skenario 7 (Laba Rugi cakupan CV/Pribadi, CV + Pribadi = gabungan) OK")

    # --- 7b. refund ke klien = pengurang omzet (bukan biaya) ---
    page.evaluate("() => { state.pengaturanPajak.aturanWp = []; }")
    o0 = page.evaluate("computeRekapPphTahun('2026', 'pribadi')")
    lr0 = page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31')")
    saldo0 = page.evaluate("kasSummary('kasUsaha').saldoAkhir")
    page.evaluate("() => state.kasUsaha.transactions.push({ id: 'r1', tanggal: '2026-03-30', tipe: 'Keluar', kategori: KATEGORI_REFUND_KLIEN, jumlah: 12000000, status: 'lunas', keterangan: 'Refund DP partisi Godong ke Gadai Sakti', extra: 'Gadai Sakti', catatan: 'BCA pribadi - e-statement' })")
    o1 = page.evaluate("computeRekapPphTahun('2026', 'pribadi')")
    assert o1["totalOmzet"] == o0["totalOmzet"] - 12000000 and o1["bulanList"][2]["omzet"] == o0["bulanList"][2]["omzet"] - 12000000
    assert o1["totalTerutang"] == o0["totalTerutang"] - 60000, (o0["totalTerutang"], o1["totalTerutang"])
    lr1 = page.evaluate("computeLabaRugi('2026-01-01', '2026-12-31')")
    assert lr1["pendapatan"] == lr0["pendapatan"] - 12000000 and lr1["beban"] == lr0["beban"], "refund mengurangi pendapatan, bukan beban"
    assert page.evaluate("kasSummary('kasUsaha').saldoAkhir") == saldo0 - 12000000
    rr = page.evaluate("computeLabaRugiRinci('2026-01-01', '2026-12-31', 'final', true, 'gabungan')")
    assert any(b["label"].startswith("Dikurangi: refund") and b["komersial"] == -12000000 for b in rr["baris"])
    assert rr["labaBasisKas"] == lr1["labaBersih"]
    assert "Refund ke Klien (Pengurang Pendapatan)" not in page.evaluate("KATEGORI_BIAYA")
    print("Skenario 7b (refund ke klien mengurangi omzet, PPh & pendapatan; bukan biaya) OK")

    # --- 8. cetak & CSV rekap pajak ---
    page.evaluate("() => { showSubtab('lk', 'pajak'); renderPajakSpt(); }")
    page.click("#spt_printBtn")
    page.wait_for_timeout(200)
    cetak = page.evaluate("document.getElementById('printArea').textContent")
    assert "A. CV Mitra Creative" in cetak and "B. Usaha Pribadi Owner" in cetak and "Kena Pajak" in cetak
    csv = page.evaluate("""() => { let hasil = null; const lama = downloadFile;
      downloadFile = (n, isi) => { hasil = isi; }; document.getElementById('spt_exportCsv').click(); downloadFile = lama; return hasil; }""")
    assert "CV (NPWP badan)" in csv and "Pribadi owner" in csv, csv
    pribadi_rows = page.evaluate("document.getElementById('spt_pribadiRows').textContent")
    assert "Tidak kena pajak" in pribadi_rows and "Rp 500.000.000" in pribadi_rows, pribadi_rows
    print("Skenario 8 (cetak & CSV rekap pajak memuat CV dan Pribadi) OK")

    # --- 9. bulan tanpa omzet CV diberi penjelasan, bukan tampak kosong ---
    page.evaluate("""() => { state.kasUsaha.transactions.push({ id: 'jan-pr', tanggal: '2025-01-15', tipe: 'Masuk', kategori: 'Pendapatan Jasa', jumlah: 7000000, status: 'lunas', keterangan: 'banner klien pribadi', wpPajak: 'pribadi' }); document.getElementById('spt_tahun').value = '2025'; renderPajakSpt(); }""")
    cv_jan = page.evaluate("document.querySelector('#spt_bulanTable tbody tr').textContent")
    assert "masuk Pribadi" in cv_jan, cv_jan
    pr_jan = page.evaluate("document.querySelector('#spt_pribadiBulanTable tbody tr').textContent")
    assert "Bebas pajak" in pr_jan, pr_jan
    page.evaluate("() => { document.getElementById('spt_tahun').value = '2026'; renderPajakSpt(); }")
    print("Skenario 9 (bulan tanpa omzet CV dijelaskan masuk Pribadi; pribadi di bawah 500 jt = bebas pajak) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_pajak_cv_pribadi")
