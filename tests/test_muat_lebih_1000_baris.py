from playwright.sync_api import sync_playwright

# Insiden 19/12: Supabase (PostgREST) memotong setiap select di batas
# "Max rows" proyek (bawaan 1000 baris) TANPA error. Kas Perusahaan Owner
# sudah >1.400 baris sehingga tiap kali aplikasi dibuka ratusan transaksi
# tidak termuat (saldo berubah-ubah, hasil impor tampak hilang).
# Yang diuji dengan klien Supabase tiruan yang meniru pemotongan itu:
# 1. hydrateSensitiveFields memuat SEMUA 2.500 transaksi Kas Perusahaan,
#    1.200 Kas Pribadi -- tanpa dobel, tanpa ada yang terlewat.
# 2. Tetap benar bila batas server LEBIH KECIL dari ukuran halaman
#    aplikasi (mis. diatur 500 di Dashboard).
# 3. buildStateFromRelational memuat >1000 laporan kerja.
# 4. Error query diteruskan (tidak dianggap "data kosong").

FAKE = """
(batasServer) => {
  const N = { kas_usaha_transaksi: 2500, kas_pribadi_transaksi: 1200, laporan_kerja: 1300 };
  const buatBaris = (tabel, i) => {
    const id = 'r' + String(i).padStart(5, '0');
    if (tabel === 'kas_usaha_transaksi')
      return { id, company_id: 'cmp', tipe: i % 2 ? 'Keluar' : 'Masuk', status: 'lunas',
               tanggal: '2026-05-01', jumlah: 1000, keterangan: 'uji ' + i, kategori: 'Biaya Bahan' };
    if (tabel === 'kas_pribadi_transaksi')
      return { id, company_id: 'cmp', tipe: 'Keluar', tanggal: '2026-05-01', jumlah: 10, keterangan: 'p' + i, kategori: 'Lainnya' };
    if (tabel === 'laporan_kerja')
      return { id, company_id: 'cmp', tanggal: '2026-05-01', proyek_id: null, catatan: 'lk' + i };
    return null;
  };
  window.__queryLog = [];
  const builder = (tabel) => {
    const q = { tabel, rangeFrom: null, rangeTo: null, orders: [], gagal: false };
    const api = {
      select() { return api; }, eq() { return api; }, or() { return api; },
      order(kol) { q.orders.push(kol); return api; },
      limit() { return api; },
      range(a, b) { q.rangeFrom = a; q.rangeTo = b; return api; },
      maybeSingle() { return Promise.resolve({ data: null, error: null }); },
      then(res, rej) {
        window.__queryLog.push({ tabel, from: q.rangeFrom, orders: q.orders.slice() });
        if (tabel === window.__tabelGagal) return Promise.resolve({ data: null, error: { message: 'boom' } }).then(res, rej);
        const total = N[tabel] || 0;
        const dari = q.rangeFrom == null ? 0 : q.rangeFrom;
        const sampai = q.rangeTo == null ? total - 1 : q.rangeTo;
        const rows = [];
        for (let i = dari; i <= Math.min(sampai, total - 1) && rows.length < batasServer; i++) rows.push(buatBaris(tabel, i));
        return Promise.resolve({ data: rows, error: null }).then(res, rej);
      }
    };
    return api;
  };
  sb = { from: builder, channel() { return { on() { return this; }, subscribe() { return this; } }; }, removeChannel() {} };
  targetCompanyId = 'cmp';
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

    # --- 1. Batas server bawaan 1000 ---
    page.evaluate(FAKE, 1000)
    hasil = page.evaluate("""async () => {
      const d = await hydrateSensitiveFields({ kasUsaha: { transactions: [] }, kasPribadi: { transactions: [] }, karyawan: [] });
      const ids = d.kasUsaha.transactions.map(t => t.id);
      return { n: ids.length, unik: new Set(ids).size, np: d.kasPribadi.transactions.length,
               orderId: window.__queryLog.filter(x => x.tabel === 'kas_usaha_transaksi').every(x => x.orders.includes('id')) };
    }""")
    assert hasil["n"] == 2500 and hasil["unik"] == 2500, f"Kas Perusahaan harus 2500 baris unik: {hasil}"
    assert hasil["np"] == 1200, f"Kas Pribadi harus 1200 baris: {hasil}"
    assert hasil["orderId"], "setiap halaman wajib berurutan id supaya tidak tumpang-tindih"
    print("Skenario 1 (batas 1000: 2500 kas usaha + 1200 kas pribadi termuat utuh) OK")

    # --- 2. Batas server lebih kecil (500) ---
    page.evaluate(FAKE, 500)
    n = page.evaluate("""async () => {
      const d = await hydrateSensitiveFields({ kasUsaha: { transactions: [] }, kasPribadi: { transactions: [] }, karyawan: [] });
      return new Set(d.kasUsaha.transactions.map(t => t.id)).size;
    }""")
    assert n == 2500, f"batas server 500 pun harus termuat 2500: {n}"
    print("Skenario 2 (batas server 500: tetap 2500 termuat) OK")

    # --- 3. buildStateFromRelational: laporan kerja > 1000 ---
    page.evaluate(FAKE, 1000)
    nlk = page.evaluate("""async () => {
      const s = await buildStateFromRelational('cmp');
      return (s.laporanKerja || []).length;
    }""")
    assert nlk == 1300, f"laporan kerja harus 1300: {nlk}"
    print("Skenario 3 (buildStateFromRelational: 1300 laporan kerja termuat) OK")

    # --- 4. Error diteruskan, bukan dianggap kosong ---
    page.evaluate(FAKE, 1000)
    page.evaluate("window.__tabelGagal = 'kas_usaha_transaksi'")
    res = page.evaluate("""async () => {
      const r = await ambilSemuaBaris(() => sb.from('kas_usaha_transaksi').select('*').eq('company_id', 'cmp'));
      const d = await hydrateSensitiveFields({ kasUsaha: { transactions: [{ id: 'lokal' }] }, kasPribadi: { transactions: [] }, karyawan: [] });
      return { adaError: !!r.error, dataNull: r.data === null, lokalUtuh: d.kasUsaha.transactions.length === 1 };
    }""")
    assert res["adaError"] and res["dataNull"], f"error harus diteruskan: {res}"
    assert res["lokalUtuh"], "query gagal tidak boleh mengosongkan transaksi kas"
    print("Skenario 4 (query gagal: error diteruskan, kas tidak dikosongkan) OK")

    assert not errors, errors
    browser.close()
    print("PASS test_muat_lebih_1000_baris")
