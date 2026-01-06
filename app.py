from flask import Flask, render_template, request, redirect, url_for, send_file, make_response, jsonify, session
import pandas as pd
from datetime import datetime
import os
import uuid
import time

app = Flask(__name__)

# --- CẤU HÌNH BẢO MẬT ---
app.secret_key = 'chuoi_bao_mat_ngau_nhien_do_ban_dat' # BẮT BUỘC ĐỂ DÙNG SESSION

# Cấu hình tài khoản đăng nhập (User : Password)
USERS = {
    'admin': '123456',  # Tên: admin, Mật khẩu: 123456
    'trucban': '123'
}

# --- CẤU HÌNH FILE ---
FILE_QUAN_NHAN = 'DanhSachQuanNhan.xlsx'
FILE_LICH_SU_CSV = 'LichSuThamGap.csv'
FILE_XUAT_EXCEL = 'BaoCao_LichSuThamGap.xlsx'
COOKIE_NAME = 'id_khach_tham_don_vi'

last_update_time = time.time()

# --- HÀM HỖ TRỢ ---
def trigger_update():
    global last_update_time
    last_update_time = time.time()

def lay_danh_sach_quan_nhan():
    try:
        df = pd.read_excel(FILE_QUAN_NHAN)
        df.columns = df.columns.str.strip()
        if 'HoTen' not in df.columns: return []
        soldiers = []
        for index, row in df.iterrows():
            soldiers.append({
                'hoten': str(row['HoTen']),
                'donvi': str(row['DonVi']),
                'capbac': str(row['CapBac'])
            })
        return soldiers
    except: return []

def luu_lich_su(data):
    df_new = pd.DataFrame([data])
    if not os.path.isfile(FILE_LICH_SU_CSV):
        df_new.to_csv(FILE_LICH_SU_CSV, index=False, encoding='utf-8-sig')
    else:
        df_new.to_csv(FILE_LICH_SU_CSV, mode='a', header=False, index=False, encoding='utf-8-sig')
    trigger_update()

def cap_nhat_ra_ve(id_khach, sdt=None):
    if not os.path.isfile(FILE_LICH_SU_CSV): return False, "Chưa có dữ liệu"
    df = pd.read_csv(FILE_LICH_SU_CSV)
    
    mask = None
    if id_khach:
        mask = df['ID'] == id_khach
    elif sdt:
        mask = (df['SDT'].astype(str) == str(sdt)) & (df['TrangThai'] != 'Đã ra về')
    
    if mask is not None and df.loc[mask].shape[0] > 0:
        gio_ve = datetime.now().strftime("%H:%M %d/%m/%Y")
        df.loc[mask, 'TrangThai'] = 'Đã ra về'
        df.loc[mask, 'ThoiGian_Ra'] = gio_ve
        df.to_csv(FILE_LICH_SU_CSV, index=False, encoding='utf-8-sig')
        trigger_update()
        ten_khach = df.loc[mask, 'HoTen_Khach'].values[0]
        return True, f"{ten_khach} - {gio_ve}"
    else:
        return False, "Không tìm thấy hoặc khách đã về rồi"

# --- ROUTES ---

@app.route('/')
def trang_chu():
    danh_sach = lay_danh_sach_quan_nhan()
    return render_template('dangky.html', list_soldiers=danh_sach)

# --- XỬ LÝ ĐĂNG NHẬP ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Kiểm tra user và pass trong từ điển USERS
        if username in USERS and USERS[username] == password:
            session['logged_in'] = True
            session['user_name'] = username
            return redirect('/quan-ly')
        else:
            error = 'Sai tên đăng nhập hoặc mật khẩu!'
            
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect('/login')

@app.route('/submit', methods=['POST'])
def xu_ly_dang_ky():
    ma_id = str(uuid.uuid4())[:8]
    info = {
        'ID': ma_id,
        'ThoiGian_DangKy': datetime.now().strftime("%H:%M %d/%m/%Y"),
        'ThoiGian_Vao': '', 
        'ThoiGian_Ra': '',  
        'HoTen_Khach': request.form.get('visitor_name'),
        'NamSinh': request.form.get('visitor_yob'),
        'CCCD': request.form.get('visitor_cccd'),
        'QuanHe': request.form.get('relationship'),
        'SDT': request.form.get('visitor_phone'),
        'QuanNhan_CanGap': request.form.get('soldier_info'),
        'TrangThai': 'Đang chờ duyệt'
    }
    luu_lich_su(info)
    
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=150x150&data={ma_id}"

    html_content = f"""
    <div style="text-align: center; margin-top: 20px; font-family: 'Segoe UI', sans-serif;">
        <h1 style="color: green;">ĐĂNG KÝ THÀNH CÔNG!</h1>
        <p>Mã số: <b>{ma_id}</b></p>
        <img src="{qr_url}" alt="QR Code" style="border: 1px solid #ddd; padding: 5px;">
        <p>Vui lòng chụp lại màn hình và chờ Trực ban gọi tên.</p>
        <a href="/" style="padding: 10px 20px; background: #2E7D32; color: white; text-decoration: none; border-radius: 5px;">Quay lại</a>
    </div>
    """
    resp = make_response(html_content)
    resp.set_cookie(COOKIE_NAME, ma_id, max_age=86400)
    return resp

# --- BẢO VỆ TRANG QUẢN LÝ ---
@app.route('/quan-ly')
def trang_quan_ly():
    if not session.get('logged_in'):
        return redirect('/login')
    return render_template('quanly.html')

@app.route('/api/updates')
def api_updates():
    # API cũng cần bảo vệ (tùy chọn, ở đây tôi để mở cho JS gọi dễ dàng)
    data = []
    if os.path.isfile(FILE_LICH_SU_CSV):
        try:
            df = pd.read_csv(FILE_LICH_SU_CSV)
            ngay_hom_nay = datetime.now().strftime("%d/%m/%Y")
            df = df[df['ThoiGian_DangKy'].astype(str).str.contains(ngay_hom_nay, na=False)]
            df = df.fillna('')
            df = df.iloc[::-1]
            data = df.to_dict('records')
        except: pass
    
    return jsonify({"last_update": last_update_time, "data": data})

@app.route('/duyet/<id_khach>')
def duyet_khach(id_khach):
    if not session.get('logged_in'): return redirect('/login') # Bảo vệ nút duyệt
    
    if os.path.isfile(FILE_LICH_SU_CSV):
        df = pd.read_csv(FILE_LICH_SU_CSV)
        df.loc[df['ID'] == id_khach, 'TrangThai'] = 'Đã chấp nhận'
        df.loc[df['ID'] == id_khach, 'ThoiGian_Vao'] = datetime.now().strftime("%H:%M %d/%m/%Y")
        df.to_csv(FILE_LICH_SU_CSV, index=False, encoding='utf-8-sig')
        trigger_update()
    return redirect('/quan-ly')

@app.route('/ra-ve', methods=['GET', 'POST'])
def ra_ve():
    if request.method == 'POST':
        if request.is_json:
            data = request.json
            ma_id = data.get('code')
            thanh_cong, msg = cap_nhat_ra_ve(ma_id)
            return jsonify({"success": thanh_cong, "msg": msg})
        else:
            sdt = request.form.get('sdt_tim_kiem')
            thanh_cong, msg = cap_nhat_ra_ve(None, sdt=sdt)
            if thanh_cong: return f"<h1 style='color:green; text-align:center;'>ĐÃ XÁC NHẬN RA VỀ: {msg}</h1><div style='text-align:center'><a href='/ra-ve'>Tiếp tục</a></div>"
            else: return f"<h1 style='color:red; text-align:center;'>LỖI: {msg} <br><a href='/ra-ve'>Thử lại</a></h1>"

    id_trong_cookie = request.cookies.get(COOKIE_NAME)
    if id_trong_cookie:
        thanh_cong, msg = cap_nhat_ra_ve(id_trong_cookie)
        if thanh_cong:
            resp = make_response(f"<h1 style='color:green; text-align:center;'>TẠM BIỆT!<br>Giờ ra: {msg}</h1>")
            resp.set_cookie(COOKIE_NAME, '', expires=0)
            return resp
            
    return render_template('ra_ve.html')

@app.route('/xuat-excel')
def xuat_excel():
    if not session.get('logged_in'): return redirect('/login') # Bảo vệ xuất file
    
    if os.path.isfile(FILE_LICH_SU_CSV):
        df = pd.read_csv(FILE_LICH_SU_CSV)
        df.to_excel(FILE_XUAT_EXCEL, index=False)
        return send_file(FILE_XUAT_EXCEL, as_attachment=True)
    return "Chưa có dữ liệu!"

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)