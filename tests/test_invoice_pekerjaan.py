import os
import tempfile

from PIL import Image
from playwright.sync_api import sync_playwright

# Permintaan Owner (2026-12-17): pekerjaan maintenance / pekerjaan lainnya
# yang DIKERJAKAN DULU baru ditagih setelah selesai tidak punya jalur
# invoice -- ditambah fitur "Invoice Pekerjaan": tagihan berrincian uraian
# pekerjaan (format cetak sama dengan addendum: PPh Final ditambahkan lalu
# DISAMARKAN ke jumlah tiap uraian) + LAMPIRAN FOTO BUKTI pekerjaan yang
# ikut tercetak. Foto juga bisa ditempel ke invoice jenis apa pun (tombol
# 📷). Yang diuji:
# 1. Buat Invoice Pekerjaan lewat modal (proyek maintenance): item + foto;
#    jumlah = subtotal + PPh; cetakan memuat perihal "Tagihan Pekerjaan",
#    kolom Spesifikasi, angka per-item tersamar (jumlahnya = total, tanpa
#    tulisan PPh), dan halaman "LAMPIRAN DOKUMENTASI PEKERJAAN" (2 foto +
#    keterangan foto).
# 2. PPh 0: total = subtotal, angka dasar tampil apa adanya.
# 3. Validasi: baris belum lengkap -> alert, invoice TIDAK dibuat.
# 4. Foto pada invoice lama (termin manual): tambah via modal 📷 ->
#    tersimpan + badge jumlah foto; cetak invoice termin ikut membawa
#    lampiran; hapus foto -> lampiran hilang dari cetakan.
# 5. Integrasi Kas: Invoice Pekerjaan di-set Dibayar -> Kas Masuk otomatis
#    sebesar total (subtotal+PPh), kwitansi bisa dicetak.
# 6. Heal PPh addendum TIDAK menyentuh Invoice Pekerjaan (pph sudah angka).

def buat_foto(path, warna):
    Image.new("RGB", (1400, 900), warna).save(path, "JPEG", quality=90)

tmp = tempfile.mkdtemp()
foto1 = os.path.join(tmp, "bukti1.jpg")
foto2 = os.path.join(tmp, "bukti2.jpg")
foto3 = os.path.join(tmp, "bukti3.jpg")
buat_foto(foto1, (180, 40, 40))
buat_foto(foto2, (40, 140, 60))
buat_foto(foto3, (40, 60, 180))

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

    page.evaluate("""
      () => {
        const proyek = { id: 'p-mnt', nama: 'Maintenance AC KLA Computer', klien: 'KLA COMPUTER', klienId: '',
          lokasi: 'Semarang', nilaiKontrak: 0, tipe: 'maintenance', status: 'berjalan',
          tanggalMulai: hariIniIso(), rencanaTermin: [], bap: [], dokumen: [], karyawanIds: [],
          subkontraktor: [], belanjaMaterial: [],
          invoices: [
            { id: 'inv-lama', nomor: '001/MC-INV/XII/2026', tanggal: hariIniIso(), keterangan: 'Tagihan servis rutin', jumlah: 500000, status: 'terkirim', tanggalBayar: '' }
          ] };
        state.proyek.push(proyek);
        saveState();
        showPage('proyek');
        showProyekDetail('p-mnt');
      }
    """)
    page.wait_for_timeout(300)

    # ===== 1. Buat Invoice Pekerjaan: 2 item + PPh 0.5 + 2 foto =====
    page.evaluate("document.getElementById('pd_invPekerjaanBtn').click()")
    page.wait_for_timeout(200)
    assert page.evaluate("document.getElementById('invPekerjaanModal').classList.contains('open')"), "modal Invoice Pekerjaan harus terbuka"
    assert page.evaluate("document.getElementById('invp_pph').value") == "0.5", "PPh default proyek maintenance = 0.5"
    page.fill("#invp_keterangan", "Tagihan pekerjaan maintenance AC — Desember")
    baris = page.locator("#invp_itemsTable tbody tr")
    baris.nth(0).locator(".invp-uraian").fill("Servis & isi ulang freon AC 1 PK")
    baris.nth(0).locator(".invp-spes").fill("Freon R32, AC split 1 PK")
    baris.nth(0).locator(".invp-vol").fill("2")
    baris.nth(0).locator(".invp-satuan").fill("unit")
    baris.nth(0).locator(".invp-harga").fill("150000")
    baris.nth(1).locator(".invp-uraian").fill("Ganti kapasitor kompresor")
    baris.nth(1).locator(".invp-harga").fill("450000")
    total_info = page.evaluate("document.getElementById('invp_totalInfo').textContent")
    assert "753.750" in total_info and "750.000" in total_info, f"preview total salah: {total_info}"
    page.set_input_files("#invp_fotoInput", [foto1, foto2])
    page.wait_for_timeout(700)
    assert page.evaluate("INVP_FOTO.length") == 2, "2 foto harus masuk pratinjau"
    page.locator("#invp_fotoPreview input[data-invp-cap='0']").fill("Unit AC setelah servis")
    page.evaluate("document.querySelector('#invPekerjaanForm button[type=submit]').click()")
    page.wait_for_timeout(500)

    page.evaluate("document.body.classList.remove('printing-quote')")  # afterprint tak terpicu di headless
    inv = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.find(i=>i.jenis==='pekerjaan')")
    assert inv, "invoice pekerjaan harus tercipta"
    assert inv["jumlah"] == 753750 and inv["pph"] == 0.5, f"jumlah/pph salah: {inv['jumlah']} / {inv['pph']}"
    assert len(inv["addendumItems"]) == 2 and inv["addendumItems"][0]["spesifikasi"] == "Freon R32, AC split 1 PK"
    assert len(inv["foto"]) == 2 and inv["foto"][0]["caption"] == "Unit AC setelah servis"
    assert inv["foto"][0]["dataUrl"].startswith("data:image/jpeg"), "foto tersimpan sebagai JPEG terkompres"

    html = page.evaluate("document.getElementById('printArea').innerHTML")
    assert "Tagihan Pekerjaan</strong> — pekerjaan telah dilaksanakan" in html, "perihal harus 'Tagihan Pekerjaan'"
    assert "Addendum" not in html, "invoice pekerjaan bukan addendum"
    assert "<th>Spesifikasi</th>" in html and "Freon R32, AC split 1 PK" in html
    # PPh tersamar: 300rb & 450rb tampil 301.500 & 452.250 (sisa pembulatan di baris akhir)
    for teks in ["Rp 301.500", "Rp 452.250", "Rp 753.750"]:
        assert teks in html, f"'{teks}' tidak ada di cetakan"
    assert "PPh Final" not in html and "Rp 300.000" not in html and "Rp 450.000" not in html, "angka dasar/PPh tidak boleh terlihat klien"
    assert "LAMPIRAN DOKUMENTASI PEKERJAAN" in html, "halaman lampiran foto harus ikut tercetak"
    assert html.count("<figure") == 2 and "Unit AC setelah servis" in html, "2 foto + keterangan harus tercetak"
    print("Skenario 1 (Invoice Pekerjaan: item+PPh tersamar+foto lampiran tercetak) OK")

    # ===== 2. PPh 0: total = subtotal, tanpa markup =====
    page.evaluate("document.getElementById('pd_invPekerjaanBtn').click()")
    page.wait_for_timeout(200)
    page.fill("#invp_pph", "0")
    baris = page.locator("#invp_itemsTable tbody tr")
    baris.nth(0).locator(".invp-uraian").fill("Perbaikan instalasi listrik")
    baris.nth(0).locator(".invp-harga").fill("1000000")
    page.evaluate("document.querySelector('.invp-hapusBaris') && document.querySelectorAll('.invp-hapusBaris')[1].click()")
    page.evaluate("document.querySelector('#invPekerjaanForm button[type=submit]').click()")
    page.wait_for_timeout(400)
    page.evaluate("document.body.classList.remove('printing-quote')")
    inv0 = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.filter(i=>i.jenis==='pekerjaan')[1]")
    assert inv0["jumlah"] == 1000000 and inv0["pph"] == 0, f"pph 0: jumlah harus 1.000.000, dapat {inv0['jumlah']}"
    html0 = page.evaluate("document.getElementById('printArea').innerHTML")
    assert "Rp 1.000.000" in html0 and "LAMPIRAN" not in html0, "pph 0 apa adanya; tanpa foto tidak ada lampiran"
    print("Skenario 2 (PPh 0: total = subtotal, tanpa lampiran bila tanpa foto) OK")

    # ===== 3. Validasi baris belum lengkap =====
    n_sebelum = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.length")
    page.evaluate("document.getElementById('pd_invPekerjaanBtn').click()")
    page.wait_for_timeout(200)
    baris = page.locator("#invp_itemsTable tbody tr")
    baris.nth(0).locator(".invp-uraian").fill("Pekerjaan tanpa harga")
    dialogs.clear()
    page.evaluate("document.querySelector('#invPekerjaanForm button[type=submit]').click()")
    page.wait_for_timeout(300)
    assert any("belum lengkap" in d for d in dialogs), f"harus ada alert baris belum lengkap: {dialogs}"
    assert page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.length") == n_sebelum, "invoice tidak boleh tercipta"
    page.evaluate("closeModals()")
    print("Skenario 3 (validasi baris belum lengkap: alert, invoice tidak dibuat) OK")

    # ===== 4. Foto pada invoice lama (manual/termin) via tombol 📷 =====
    page.evaluate("document.querySelector('[data-foto-invoice=\"inv-lama\"]').click()")
    page.wait_for_timeout(200)
    assert page.evaluate("document.getElementById('invFotoModal').classList.contains('open')"), "modal foto harus terbuka"
    page.set_input_files("#invf_fotoInput", [foto3])
    page.wait_for_timeout(700)
    inv_lama = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.find(i=>i.id==='inv-lama')")
    assert len(inv_lama["foto"]) == 1, "foto harus tersimpan ke invoice lama"
    badge = page.evaluate("document.querySelector('[data-foto-invoice=\"inv-lama\"]').textContent")
    assert "1" in badge, f"badge jumlah foto harus tampil: {badge}"
    page.evaluate("""
      () => {
        const p = state.proyek.find(x=>x.id==='p-mnt');
        printInvoice(p, p.invoices.find(i=>i.id==='inv-lama'));
      }
    """)
    page.wait_for_timeout(200)
    page.evaluate("document.body.classList.remove('printing-quote')")
    html_lama = page.evaluate("document.getElementById('printArea').innerHTML")
    assert "LAMPIRAN DOKUMENTASI PEKERJAAN" in html_lama, "invoice lama berfoto harus membawa lampiran"
    # hapus foto -> lampiran hilang
    page.evaluate("document.querySelector('[data-invf-del=\"0\"]').click()")
    page.wait_for_timeout(300)
    inv_lama = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.find(i=>i.id==='inv-lama')")
    assert len(inv_lama["foto"]) == 0, "foto harus terhapus"
    page.evaluate("""
      () => {
        const p = state.proyek.find(x=>x.id==='p-mnt');
        printInvoice(p, p.invoices.find(i=>i.id==='inv-lama'));
      }
    """)
    page.evaluate("document.body.classList.remove('printing-quote')")
    html_lama2 = page.evaluate("document.getElementById('printArea').innerHTML")
    assert "LAMPIRAN DOKUMENTASI PEKERJAAN" not in html_lama2, "tanpa foto tidak ada lampiran"
    page.evaluate("closeModals()")
    print("Skenario 4 (foto bukti pada invoice lama: tambah/badge/cetak lampiran/hapus) OK")

    # ===== 5. Dibayar -> Kas Masuk otomatis + kwitansi =====
    inv_id = page.evaluate("state.proyek.find(x=>x.id==='p-mnt').invoices.find(i=>i.jenis==='pekerjaan').id")
    page.evaluate(f"""
      () => {{
        const sel = document.querySelector('select.inv-status[data-id="{inv_id}"]');
        sel.value = 'dibayar';
        sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
      }}
    """)
    page.wait_for_timeout(500)
    txn = page.evaluate(f"state.kasUsaha.transactions.find(t=>t.sumberInvoiceId==='{inv_id}')")
    assert txn and txn["jumlah"] == 753750 and txn["tipe"] == "Masuk", f"Kas Masuk otomatis salah: {txn}"
    page.evaluate(f"document.querySelector('[data-print-kwitansi=\"{inv_id}\"]').click()")
    page.wait_for_timeout(200)
    page.evaluate("document.body.classList.remove('printing-quote')")
    html_kw = page.evaluate("document.getElementById('printArea').innerHTML")
    assert "KWITANSI" in html_kw and "Rp 753.750" in html_kw, "kwitansi harus tercetak dengan total benar"
    print("Skenario 5 (Dibayar -> Kas Masuk otomatis 753.750 + kwitansi) OK")

    # ===== 6. Heal PPh addendum tidak menyentuh Invoice Pekerjaan =====
    sebelum = page.evaluate("JSON.stringify(state.proyek.find(x=>x.id==='p-mnt').invoices.filter(i=>i.jenis==='pekerjaan').map(i=>({j:i.jumlah,p:i.pph})))")
    page.evaluate("healInvoiceAddendumPph(); renderAll();")
    page.wait_for_timeout(400)
    sesudah = page.evaluate("JSON.stringify(state.proyek.find(x=>x.id==='p-mnt').invoices.filter(i=>i.jenis==='pekerjaan').map(i=>({j:i.jumlah,p:i.pph})))")
    assert sebelum == sesudah, f"heal tidak boleh mengubah invoice pekerjaan: {sebelum} vs {sesudah}"
    print("Skenario 6 (heal PPh addendum tidak mengubah Invoice Pekerjaan) OK")

    js_errors = [e for e in errors if "favicon" not in e and "Failed to load resource" not in e]
    assert not js_errors, f"Error JS: {js_errors}"
    print()
    print("SEMUA SKENARIO PASS (6 skenario)")
    browser.close()
