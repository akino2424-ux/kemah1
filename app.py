from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from datetime import datetime
import os
import sqlite3
import time
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'kemah-dogal-urunler-2025')
app.config['UPLOAD_FOLDER'] = 'static/uploads'

# Uygulama uzantılarını başlat
bcrypt = Bcrypt(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Bu sayfaya erişmek için giriş yapmalısınız.'

# Upload klasörünü oluştur
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Veritabanı bağlantısı
def get_db_connection():
    conn = sqlite3.connect('kemah.db')
    conn.row_factory = sqlite3.Row
    return conn

# Ziyaretçi takip fonksiyonu
def track_visitor(request):
    ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', '127.0.0.1'))
    user_agent = request.headers.get('User-Agent', 'Unknown')
    page_visited = request.path
    
    conn = get_db_connection()
    
    # Aynı IP'den daha önce ziyaret var mı kontrol et
    existing_visitor = conn.execute('SELECT * FROM visitors WHERE ip_address = ?', (ip_address,)).fetchone()
    
    if existing_visitor:
        # Ziyaret sayısını artır ve son ziyaret tarihini güncelle
        conn.execute('''
            UPDATE visitors 
            SET visit_count = visit_count + 1, 
                last_visit = CURRENT_TIMESTAMP,
                page_visited = ?
            WHERE ip_address = ?
        ''', (page_visited, ip_address))
    else:
        # Yeni ziyaretçi ekle
        conn.execute('''
            INSERT INTO visitors (ip_address, user_agent, page_visited)
            VALUES (?, ?, ?)
        ''', (ip_address, user_agent, page_visited))
    
    conn.commit()
    conn.close()

# Basit User sınıfı
class User(UserMixin):
    def __init__(self, id, username, email, password, first_name, last_name, phone=None, address=None, is_admin=False):
        self.id = id
        self.username = username
        self.email = email
        self.password = password
        self.first_name = first_name
        self.last_name = last_name
        self.phone = phone
        self.address = address
        self.is_admin = is_admin

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    user_data = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    
    if user_data:
        return User(
            id=user_data['id'],
            username=user_data['username'],
            email=user_data['email'],
            password=user_data['password'],
            first_name=user_data['first_name'],
            last_name=user_data['last_name'],
            phone=user_data['phone'],
            address=user_data['address'],
            is_admin=bool(user_data['is_admin'])
        )
    return None

# Veritabanını başlat - GÜNCEL ŞEMA
def init_db():
    conn = get_db_connection()
    
    # Tabloları oluştur
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            first_name TEXT NOT NULL,
            last_name TEXT NOT NULL,
            phone TEXT,
            address TEXT,
            ip_address TEXT,
            is_admin BOOLEAN DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS visitors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ip_address TEXT NOT NULL,
            user_agent TEXT,
            page_visited TEXT,
            visit_count INTEGER DEFAULT 1,
            first_visit TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            last_visit TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT,
            parent_id INTEGER,
            image TEXT,
            is_active BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT NOT NULL,
            description TEXT,
            short_description TEXT,
            price REAL NOT NULL,
            stock_quantity INTEGER DEFAULT 0,
            image TEXT,
            weight TEXT,
            brand TEXT,
            is_active BOOLEAN DEFAULT 1,
            is_featured BOOLEAN DEFAULT 0,
            is_new BOOLEAN DEFAULT 0,
            category_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            total_amount REAL NOT NULL,
            status TEXT DEFAULT 'pending',
            payment_status TEXT DEFAULT 'pending',
            shipping_address TEXT NOT NULL,
            billing_address TEXT,
            phone TEXT,
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            price REAL NOT NULL,
            total REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
    ''')
    
    conn.execute('''
        CREATE TABLE IF NOT EXISTS blogs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            content TEXT NOT NULL,
            excerpt TEXT,
            image TEXT,
            is_published BOOLEAN DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # Ürün resimleri tablosu
    conn.execute('''
        CREATE TABLE IF NOT EXISTS product_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            image_filename TEXT NOT NULL,
            is_primary BOOLEAN DEFAULT 0,
            display_order INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
        )
    ''')
    
    # Admin kullanıcı oluştur
    admin_user = conn.execute('SELECT * FROM users WHERE username = ?', ('admin',)).fetchone()
    if not admin_user:
        hashed_password = bcrypt.generate_password_hash('admin123').decode('utf-8')
        conn.execute('''
            INSERT INTO users (username, email, password, first_name, last_name, is_admin)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('admin', 'admin@kemah.com.tr', hashed_password, 'Admin', 'User', 1))
    
    # Test kullanıcısı oluştur
    test_user = conn.execute('SELECT * FROM users WHERE username = ?', ('test',)).fetchone()
    if not test_user:
        hashed_password = bcrypt.generate_password_hash('test123').decode('utf-8')
        conn.execute('''
            INSERT INTO users (username, email, password, first_name, last_name, is_admin)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', ('test', 'test@kemah.com.tr', hashed_password, 'Test', 'User', 0))
    
    # Kategoriler zaten veritabanında mevcut
    
    # Ürünler zaten veritabanında mevcut
    
    # Blog yazıları zaten veritabanında mevcut
    
    conn.commit()
    conn.close()
    print("Veritabanı başarıyla oluşturuldu!")

# Ana Sayfa
@app.route('/')
def index():
    # Ziyaretçi takibi
    track_visitor(request)
    
    conn = get_db_connection()
    
    # Öne çıkan ürünler
    featured_products = conn.execute('''
        SELECT p.*, c.name as category_name,
               CASE 
                   WHEN p.is_new = 1 OR datetime(p.created_at) > datetime('now', '-30 days') THEN 1 
                   ELSE 0 
               END as is_new
        FROM products p 
        JOIN categories c ON p.category_id = c.id 
        WHERE p.is_featured = 1 AND p.is_active = 1 
        LIMIT 8
    ''').fetchall()
    
    # Kategoriler
    categories = conn.execute('''
        SELECT * FROM categories 
        WHERE is_active = 1 AND parent_id IS NULL
    ''').fetchall()
    
    # Yeni ürünler
    recent_products = conn.execute('''
        SELECT p.*, c.name as category_name,
               CASE 
                   WHEN p.is_new = 1 OR datetime(p.created_at) > datetime('now', '-30 days') THEN 1 
                   ELSE 0 
               END as is_new
        FROM products p 
        JOIN categories c ON p.category_id = c.id 
        WHERE p.is_active = 1 
        ORDER BY p.created_at DESC 
        LIMIT 6
    ''').fetchall()
    
    # Blog yazıları
    blogs = conn.execute('''
        SELECT * FROM blogs 
        WHERE is_published = 1 
        ORDER BY created_at DESC 
        LIMIT 3
    ''').fetchall()
    
    conn.close()
    
    return render_template('index.html', 
                         featured_products=featured_products,
                         categories=categories,
                         recent_products=recent_products,
                         blogs=blogs)

# Kullanıcı Kayıt
@app.route('/kayit', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        phone = request.form.get('phone')
        
        conn = get_db_connection()
        
        # Kullanıcı var mı kontrol et
        existing_user = conn.execute('SELECT * FROM users WHERE username = ? OR email = ?', (username, email)).fetchone()
        
        if existing_user:
            flash('Bu kullanıcı adı veya e-posta adresi zaten kullanılıyor!', 'error')
            conn.close()
            return render_template('register.html')
        
        # Yeni kullanıcı oluştur
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', 'Unknown'))
        conn.execute('''
            INSERT INTO users (username, email, password, first_name, last_name, phone, ip_address)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (username, email, hashed_password, first_name, last_name, phone, ip_address))
        
        conn.commit()
        conn.close()
        
        flash('Kayıt başarılı! Giriş yapabilirsiniz.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

# Kullanıcı Giriş
@app.route('/giris', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        remember = request.form.get('remember') == 'on'
        
        # Admin girişi
        if username == 'admin' and password == 'admin123':
            # IP adresini güncelle
            ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', '127.0.0.1'))
            conn = get_db_connection()
            conn.execute('UPDATE users SET ip_address = ? WHERE username = ?', (ip_address, username))
            conn.commit()
            conn.close()
            
            user = User(
                id=1,
                username='admin',
                email='admin@kemah.com.tr',
                password='admin123',
                first_name='Admin',
                last_name='User',
                phone=None,
                address=None,
                is_admin=True
            )
            login_user(user, remember=remember)
            flash('Admin olarak giriş yapıldı!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('admin_dashboard'))
        
        # Test kullanıcısı
        elif username == 'test' and password == 'test123':
            # IP adresini güncelle
            ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', '127.0.0.1'))
            conn = get_db_connection()
            conn.execute('UPDATE users SET ip_address = ? WHERE username = ?', (ip_address, username))
            conn.commit()
            conn.close()
            
            user = User(
                id=2,
                username='test',
                email='test@kemah.com.tr',
                password='test123',
                first_name='Test',
                last_name='User',
                phone=None,
                address=None,
                is_admin=False
            )
            login_user(user, remember=remember)
            flash('Test kullanıcısı olarak giriş yapıldı!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('index'))
        
        else:
            # Veritabanından kullanıcı kontrolü
            conn = get_db_connection()
            user_data = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
            
            if user_data and bcrypt.check_password_hash(user_data['password'], password):
                # IP adresini güncelle
                ip_address = request.environ.get('HTTP_X_FORWARDED_FOR', request.environ.get('REMOTE_ADDR', '127.0.0.1'))
                conn.execute('UPDATE users SET ip_address = ? WHERE id = ?', (ip_address, user_data['id']))
                conn.commit()
                
                user = User(
                    id=user_data['id'],
                    username=user_data['username'],
                    email=user_data['email'],
                    password=user_data['password'],
                    first_name=user_data['first_name'],
                    last_name=user_data['last_name'],
                    phone=user_data['phone'],
                    address=user_data['address'],
                    is_admin=bool(user_data['is_admin'])
                )
                login_user(user, remember=remember)
                flash('Giriş başarılı!', 'success')
                next_page = request.args.get('next')
                conn.close()
                return redirect(next_page) if next_page else redirect(url_for('index'))
            else:
                flash('Kullanıcı adı veya şifre hatalı!', 'error')
            
            conn.close()
    
    return render_template('login.html')

# Çıkış
@app.route('/cikis')
@login_required
def logout():
    logout_user()
    flash('Başarıyla çıkış yaptınız!', 'info')
    return redirect(url_for('index'))

# Ürün Kategorileri
@app.route('/kategori/<slug>')
def category(slug):
    conn = get_db_connection()
    category = conn.execute('SELECT * FROM categories WHERE slug = ? AND is_active = 1', (slug,)).fetchone()
    
    if not category:
        flash('Kategori bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    products = conn.execute('''
        SELECT p.*, c.name as category_name,
               CASE 
                   WHEN p.is_new = 1 OR datetime(p.created_at) > datetime('now', '-30 days') THEN 1 
                   ELSE 0 
               END as is_new
        FROM products p 
        JOIN categories c ON p.category_id = c.id 
        WHERE p.category_id = ? AND p.is_active = 1
    ''', (category['id'],)).fetchall()
    
    # Alt kategorileri getir
    children = conn.execute('''
        SELECT * FROM categories 
        WHERE parent_id = ? AND is_active = 1
        ORDER BY name
    ''', (category['id'],)).fetchall()
    
    conn.close()
    return render_template('category.html', category=category, products=products, children=children)

# Ürün Detayı
@app.route('/urun/<slug>')
def product_detail(slug):
    conn = get_db_connection()
    product = conn.execute('''
        SELECT p.*, c.name as category_name 
        FROM products p 
        JOIN categories c ON p.category_id = c.id 
        WHERE p.slug = ? AND p.is_active = 1
    ''', (slug,)).fetchone()
    
    if not product:
        flash('Ürün bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    related_products = conn.execute('''
        SELECT p.*, c.name as category_name 
        FROM products p 
        JOIN categories c ON p.category_id = c.id 
        WHERE p.category_id = ? AND p.id != ? AND p.is_active = 1
        LIMIT 4
    ''', (product['category_id'], product['id'])).fetchall()
    
    # Ürün resimlerini getir
    product_images = conn.execute('''
        SELECT * FROM product_images 
        WHERE product_id = ? 
        ORDER BY is_primary DESC, display_order ASC
    ''', (product['id'],)).fetchall()
    
    conn.close()
    return render_template('product_detail.html', product=product, related_products=related_products, product_images=product_images)

# Sepet
@app.route('/sepet')
@login_required
def cart():
    conn = get_db_connection()
    cart_items = conn.execute('''
        SELECT ci.*, p.name, p.price, p.image, c.name as category_name
        FROM cart_items ci
        JOIN products p ON ci.product_id = p.id
        JOIN categories c ON p.category_id = c.id
        WHERE ci.user_id = ?
    ''', (current_user.id,)).fetchall()
    
    total = sum(item['quantity'] * item['price'] for item in cart_items)
    conn.close()
    
    return render_template('cart.html', cart_items=cart_items, total=total)

# Sepete Ekleme
@app.route('/sepet/ekle', methods=['POST'])
@login_required
def add_to_cart():
    product_id = request.form.get('product_id')
    quantity = int(request.form.get('quantity', 1))
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    
    if not product:
        flash('Ürün bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('index'))
    
    # Mevcut sepet öğesini kontrol et
    existing_item = conn.execute('''
        SELECT * FROM cart_items 
        WHERE user_id = ? AND product_id = ?
    ''', (current_user.id, product_id)).fetchone()
    
    if existing_item:
        conn.execute('''
            UPDATE cart_items 
            SET quantity = quantity + ? 
            WHERE user_id = ? AND product_id = ?
        ''', (quantity, current_user.id, product_id))
    else:
        conn.execute('''
            INSERT INTO cart_items (user_id, product_id, quantity)
            VALUES (?, ?, ?)
        ''', (current_user.id, product_id, quantity))
    
    conn.commit()
    conn.close()
    
    flash('Ürün sepete eklendi!', 'success')
    return redirect(url_for('cart'))

# Sepetten Çıkarma
@app.route('/sepet/cikar/<int:item_id>', methods=['POST'])
@login_required
def remove_from_cart(item_id):
    conn = get_db_connection()
    cart_item = conn.execute('''
        SELECT * FROM cart_items 
        WHERE id = ? AND user_id = ?
    ''', (item_id, current_user.id)).fetchone()
    
    if cart_item:
        conn.execute('DELETE FROM cart_items WHERE id = ?', (item_id,))
        conn.commit()
        flash('Ürün sepetten çıkarıldı!', 'info')
    
    conn.close()
    return redirect(url_for('cart'))

# Blog
@app.route('/blog')
def blog_list():
    conn = get_db_connection()
    blogs = conn.execute('''
        SELECT * FROM blogs 
        WHERE is_published = 1 
        ORDER BY created_at DESC
    ''').fetchall()
    conn.close()
    return render_template('blog_list.html', blogs=blogs)

@app.route('/blog/<slug>')
def blog_detail(slug):
    conn = get_db_connection()
    blog = conn.execute('SELECT * FROM blogs WHERE slug = ? AND is_published = 1', (slug,)).fetchone()
    conn.close()
    
    if not blog:
        flash('Blog yazısı bulunamadı!', 'error')
        return redirect(url_for('blog_list'))
    
    return render_template('blog_detail.html', blog=blog)

# İletişim
@app.route('/iletisim')
def contact():
    return render_template('contact.html')

# Admin Panel
@app.route('/admin')
@login_required
def admin_dashboard():
    if not current_user.is_authenticated:
        flash('Giriş yapmanız gerekiyor!', 'error')
        return redirect(url_for('login'))
    
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    conn = get_db_connection()
    
    # İstatistikler
    stats = {
        'total_products': conn.execute('SELECT COUNT(*) as count FROM products').fetchone()['count'],
        'total_orders': conn.execute('SELECT COUNT(*) as count FROM orders').fetchone()['count'],
        'total_users': conn.execute('SELECT COUNT(*) as count FROM users').fetchone()['count'],
        'total_categories': conn.execute('SELECT COUNT(*) as count FROM categories').fetchone()['count']
    }
    
    # Son siparişler
    recent_orders = conn.execute('''
        SELECT o.*, u.first_name, u.last_name 
        FROM orders o 
        JOIN users u ON o.user_id = u.id 
        ORDER BY o.created_at DESC 
        LIMIT 10
    ''').fetchall()
    
    conn.close()
    
    return render_template('admin/dashboard.html', stats=stats, recent_orders=recent_orders)

# Admin - Ürün Yönetimi
@app.route('/admin/urunler')
@login_required
def admin_products():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    products = conn.execute('''
        SELECT p.*, c.name as category_name, c.image as category_image 
        FROM products p 
        JOIN categories c ON p.category_id = c.id
    ''').fetchall()
    conn.close()
    
    return render_template('admin/products.html', products=products)

# Ürün Ekleme - YENİ SİSTEM
@app.route('/admin/urunler/ekle', methods=['GET', 'POST'])
@login_required
def admin_add_product():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        print("=== ÜRÜN EKLEME BAŞLADI ===")
        print(f"Form verileri: {dict(request.form)}")
        
        # Form verilerini al
        name = request.form.get('name')
        slug = request.form.get('slug')
        description = request.form.get('description', '')
        short_description = request.form.get('short_description', '')
        price = request.form.get('price', '0')
        stock_quantity = request.form.get('stock_quantity', '0')
        category_id = request.form.get('category_id', '1')
        weight = request.form.get('weight', '')
        brand = request.form.get('brand', '')
        is_featured = 'is_featured' in request.form
        is_new = 'is_new' in request.form
        
        # Çoklu dosya yükleme işlemi
        image_files = request.files.getlist('images')
        uploaded_images = []
        
        for i, file in enumerate(image_files):
            if file and file.filename:
                # Dosya adını güvenli hale getir
                filename = secure_filename(file.filename)
                # Unique dosya adı oluştur
                image_filename = f"{slug}_{int(time.time())}_{i}_{filename}"
                # Dosyayı kaydet
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))
                uploaded_images.append({
                    'filename': image_filename,
                    'is_primary': i == 0,  # İlk resim ana resim
                    'display_order': i
                })
        
        # Ana resim olarak ilk yüklenen resmi kullan
        main_image = uploaded_images[0]['filename'] if uploaded_images else None
        
        print(f"İşlenen veriler: name={name}, slug={slug}, price={price}, category_id={category_id}")
        
        try:
            # Veritabanına kaydet
            conn = get_db_connection()
            cursor = conn.execute('''
                INSERT INTO products (name, slug, description, short_description, price, stock_quantity, image, category_id, weight, brand, is_featured, is_new)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (name, slug, description, short_description, price, stock_quantity, main_image, category_id, weight, brand, is_featured, is_new))
            
            product_id = cursor.lastrowid
            
            # Çoklu resimleri kaydet
            for img in uploaded_images:
                conn.execute('''
                    INSERT INTO product_images (product_id, image_filename, is_primary, display_order)
                    VALUES (?, ?, ?, ?)
                ''', (product_id, img['filename'], img['is_primary'], img['display_order']))
            
            conn.commit()
            conn.close()
            
            print("=== ÜRÜN BAŞARIYLA KAYDEDİLDİ ===")
            flash('Ürün eklendi!', 'success')
            return redirect(url_for('admin_products'))
        except Exception as e:
            print(f"=== HATA: {str(e)} ===")
            flash(f'Hata: {str(e)}', 'error')
            return redirect(url_for('admin_add_product'))
    
    # Formu göster
    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories WHERE is_active = 1').fetchall()
    conn.close()
    
    return render_template('admin/add_product.html', categories=categories)

# Admin - Ürün Düzenleme
@app.route('/admin/urunler/duzenle/<int:product_id>', methods=['GET', 'POST'])
@login_required
def admin_edit_product(product_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    
    if request.method == 'POST':
        # Form verilerini al
        name = request.form.get('name', '').strip()
        slug = request.form.get('slug', '').strip()
        description = request.form.get('description', '').strip()
        short_description = request.form.get('short_description', '').strip()
        price = request.form.get('price', '0').strip()
        stock_quantity = request.form.get('stock_quantity', '0').strip()
        is_active = 'is_active' in request.form
        category_id = request.form.get('category_id', '1').strip()
        weight = request.form.get('weight', '').strip()
        brand = request.form.get('brand', '').strip()
        is_featured = 'is_featured' in request.form
        is_new = 'is_new' in request.form
        
        # Çoklu resim yükleme
        image_files = request.files.getlist('images')
        uploaded_images = []
        
        for i, file in enumerate(image_files):
            if file and file.filename:
                filename = secure_filename(file.filename)
                image_filename = f"{slug}_{int(time.time())}_{i}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))
                uploaded_images.append({
                    'filename': image_filename,
                    'is_primary': i == 0,
                    'display_order': i
                })
                print(f"Ürün resmi yüklendi: {image_filename}")
        
        # Ana resim olarak ilk yüklenen resmi kullan
        main_image = uploaded_images[0]['filename'] if uploaded_images else None
        
        # Boş alan kontrolü
        if not name:
            flash('Ürün adı boş olamaz!', 'error')
            conn.close()
            return redirect(url_for('admin_edit_product', product_id=product_id))
        
        if not slug:
            flash('URL slug boş olamaz!', 'error')
            conn.close()
            return redirect(url_for('admin_edit_product', product_id=product_id))
        
        # Sayısal değer kontrolü
        try:
            price_float = float(price)
            stock_int = int(stock_quantity)
            category_int = int(category_id)
        except ValueError:
            flash('Fiyat ve stok sayısal değer olmalıdır!', 'error')
            conn.close()
            return redirect(url_for('admin_edit_product', product_id=product_id))
        
        try:
            # Slug kontrolü (kendi ID'si hariç)
            existing = conn.execute('SELECT id FROM products WHERE slug = ? AND id != ?', (slug, product_id)).fetchone()
            if existing:
                flash('Bu URL slug zaten kullanılıyor!', 'error')
                conn.close()
                return redirect(url_for('admin_edit_product', product_id=product_id))
            
            # Ürünü güncelle
            if main_image:
                # Yeni resim yüklendi, image kolonunu güncelle
                conn.execute('''
                    UPDATE products 
                    SET name = ?, slug = ?, description = ?, short_description = ?, 
                        price = ?, stock_quantity = ?, is_active = ?, category_id = ?, 
                        weight = ?, brand = ?, is_featured = ?, is_new = ?, image = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (name, slug, description, short_description, price_float, stock_int, 
                      is_active, category_int, weight, brand, is_featured, is_new, main_image, product_id))
            else:
                # Resim yüklenmedi, image kolonunu güncelleme
                conn.execute('''
                    UPDATE products 
                    SET name = ?, slug = ?, description = ?, short_description = ?, 
                        price = ?, stock_quantity = ?, is_active = ?, category_id = ?, 
                        weight = ?, brand = ?, is_featured = ?, is_new = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (name, slug, description, short_description, price_float, stock_int, 
                      is_active, category_int, weight, brand, is_featured, is_new, product_id))
            
            # Yeni resimleri ekle
            for img in uploaded_images:
                conn.execute('''
                    INSERT INTO product_images (product_id, image_filename, is_primary, display_order)
                    VALUES (?, ?, ?, ?)
                ''', (product_id, img['filename'], img['is_primary'], img['display_order']))
            
            conn.commit()
            conn.close()
            
            flash('Ürün başarıyla güncellendi!', 'success')
            return redirect(url_for('admin_products'))
            
        except Exception as e:
            conn.close()
            flash(f'Hata: {str(e)}', 'error')
            return redirect(url_for('admin_edit_product', product_id=product_id))
    
    # Ürün bilgilerini getir
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    if not product:
        flash('Ürün bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_products'))
    
    categories = conn.execute('SELECT * FROM categories WHERE is_active = 1').fetchall()
    
    # Ürün resimlerini getir
    product_images = conn.execute('''
        SELECT * FROM product_images 
        WHERE product_id = ? 
        ORDER BY is_primary DESC, display_order ASC
    ''', (product_id,)).fetchall()
    
    conn.close()
    
    return render_template('admin/edit_product.html', product=product, categories=categories, product_images=product_images)

# Admin - Ürün Silme
@app.route('/admin/urunler/sil/<int:product_id>', methods=['POST'])
@login_required
def admin_delete_product(product_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    
    # Ürün var mı kontrol et
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    if not product:
        flash('Ürün bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_products'))
    
    # Ürünü sil
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    
    flash('Ürün başarıyla silindi!', 'success')
    return redirect(url_for('admin_products'))

# Admin - Ürün Resmi Silme
@app.route('/admin/urunler/resim-sil/<int:image_id>', methods=['POST'])
@login_required
def admin_delete_product_image(image_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    
    # Resim bilgilerini getir
    image_info = conn.execute('SELECT * FROM product_images WHERE id = ?', (image_id,)).fetchone()
    if not image_info:
        flash('Resim bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_products'))
    
    # Ana resim ise ürünün ana resmini NULL yap
    if image_info['is_primary']:
        conn.execute('UPDATE products SET image = NULL WHERE id = ?', (image_info['product_id'],))
    
    # Resmi veritabanından sil
    conn.execute('DELETE FROM product_images WHERE id = ?', (image_id,))
    
    # Dosyayı da sil
    try:
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], image_info['image_filename'])
        if os.path.exists(file_path):
            os.remove(file_path)
    except Exception as e:
        print(f"Dosya silinemedi: {e}")
    
    conn.commit()
    conn.close()
    
    flash('Resim başarıyla silindi!', 'success')
    return redirect(url_for('admin_edit_product', product_id=image_info['product_id']))

# Admin - Kategori Yönetimi
@app.route('/admin/kategoriler')
@login_required
def admin_categories():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    categories = conn.execute('SELECT * FROM categories').fetchall()
    conn.close()
    
    return render_template('admin/categories.html', categories=categories)

# Kategori Ekleme - YENİ SİSTEM
@app.route('/admin/kategoriler/ekle', methods=['GET', 'POST'])
@login_required
def admin_add_category():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        print("=== KATEGORİ EKLEME BAŞLADI ===")
        print(f"Form verileri: {dict(request.form)}")
        
        # Form verilerini al
        name = request.form.get('name')
        slug = request.form.get('slug')
        description = request.form.get('description', '')
        parent_id = request.form.get('parent_id', '')
        is_active = 'is_active' in request.form
        
        print(f"İşlenen veriler: name={name}, slug={slug}, parent_id={parent_id}")
        
        # parent_id'yi düzelt
        if parent_id:
            parent_id = int(parent_id)
        else:
            parent_id = None
        
        # Resim yükleme
        image_filename = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                filename = secure_filename(file.filename)
                image_filename = f"{slug}_{int(time.time())}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))
                print(f"Resim yüklendi: {image_filename}")
        
        try:
            # Veritabanına kaydet
            conn = get_db_connection()
            conn.execute('''
                INSERT INTO categories (name, slug, description, parent_id, image, is_active)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (name, slug, description, parent_id, image_filename, is_active))
            conn.commit()
            conn.close()
            
            print("=== KATEGORİ BAŞARIYLA KAYDEDİLDİ ===")
            flash('Kategori eklendi!', 'success')
            return redirect(url_for('admin_categories'))
        except Exception as e:
            print(f"=== KATEGORİ HATASI: {str(e)} ===")
            flash(f'Hata: {str(e)}', 'error')
            return redirect(url_for('admin_categories'))
        
    return redirect(url_for('admin_categories'))

# Admin - Kategori Düzenleme
@app.route('/admin/kategoriler/duzenle/<int:category_id>', methods=['GET', 'POST'])
@login_required
def admin_edit_category(category_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
        
    if request.method == 'POST':
        print("=== KATEGORİ DÜZENLEME BAŞLADI ===")
        print(f"Form verileri: {dict(request.form)}")
        
        # Form verilerini al
        name = request.form.get('name')
        slug = request.form.get('slug')
        description = request.form.get('description', '')
        parent_id = request.form.get('parent_id', '')
        is_active = 'is_active' in request.form
        
        print(f"İşlenen veriler: name={name}, slug={slug}, parent_id={parent_id}")
        
        # parent_id'yi düzelt
        if parent_id:
            parent_id = int(parent_id)
        else:
            parent_id = None
        
        # Resim yükleme
        image_filename = None
        if 'image' in request.files:
            file = request.files['image']
            if file and file.filename:
                filename = secure_filename(file.filename)
                image_filename = f"{slug}_{int(time.time())}_{filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))
                print(f"Resim yüklendi: {image_filename}")
        
        try:
            # Slug kontrolü (kendi ID'si hariç)
            existing = conn.execute('SELECT id FROM categories WHERE slug = ? AND id != ?', (slug, category_id)).fetchone()
            if existing:
                flash('Bu URL slug zaten kullanılıyor!', 'error')
                conn.close()
                return redirect(url_for('admin_edit_category', category_id=category_id))
            
            # Kategoriyi güncelle
            conn.execute('''
                UPDATE categories 
                SET name = ?, slug = ?, description = ?, parent_id = ?, image = ?, is_active = ?
                WHERE id = ?
            ''', (name, slug, description, parent_id, image_filename, is_active, category_id))
            
            conn.commit()
            conn.close()
            
            print("=== KATEGORİ BAŞARIYLA GÜNCELLENDİ ===")
            flash('Kategori başarıyla güncellendi!', 'success')
            return redirect(url_for('admin_categories'))
            
        except Exception as e:
            print(f"=== KATEGORİ GÜNCELLEME HATASI: {str(e)} ===")
            conn.close()
            flash(f'Hata: {str(e)}', 'error')
            return redirect(url_for('admin_edit_category', category_id=category_id))
    
    # Kategori bilgilerini getir
    category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
    if not category:
        flash('Kategori bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_categories'))
    
    # Tüm kategorileri getir (parent seçimi için)
    all_categories = conn.execute('SELECT * FROM categories WHERE id != ? AND is_active = 1', (category_id,)).fetchall()
    conn.close()
    
    return render_template('admin/edit_category.html', category=category, all_categories=all_categories)

# Admin - Kategori Silme
@app.route('/admin/kategoriler/sil/<int:category_id>', methods=['POST'])
@login_required
def admin_delete_category(category_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    print(f"=== KATEGORİ SİLME BAŞLADI: {category_id} ===")
    
    conn = get_db_connection()
    
    # Kategori var mı kontrol et
    category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
    if not category:
        print("Kategori bulunamadı")
        flash('Kategori bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_categories'))
    
    # Bu kategoride ürün var mı kontrol et
    products_count = conn.execute('SELECT COUNT(*) as count FROM products WHERE category_id = ?', (category_id,)).fetchone()['count']
    if products_count > 0:
        print(f"Kategoride {products_count} ürün bulundu, ürünler de silinecek")
        # Ürünleri de sil
        conn.execute('DELETE FROM products WHERE category_id = ?', (category_id,))
    
    # Alt kategoriler var mı kontrol et
    subcategories_count = conn.execute('SELECT COUNT(*) as count FROM categories WHERE parent_id = ?', (category_id,)).fetchone()['count']
    if subcategories_count > 0:
        print(f"Kategoride {subcategories_count} alt kategori bulundu")
        flash('Bu kategorinin alt kategorileri bulunduğu için silinemez!', 'error')
        conn.close()
        return redirect(url_for('admin_categories'))
    
    # Kategoriyi sil
    conn.execute('DELETE FROM categories WHERE id = ?', (category_id,))
    conn.commit()
    conn.close()
    
    if products_count > 0:
        print(f"=== KATEGORİ VE {products_count} ÜRÜN BAŞARIYLA SİLİNDİ ===")
        flash(f'Kategori ve {products_count} ürün başarıyla silindi!', 'success')
    else:
        print("=== KATEGORİ BAŞARIYLA SİLİNDİ ===")
        flash('Kategori başarıyla silindi!', 'success')
    
    return redirect(url_for('admin_categories'))

# Admin - Kategori Zorla Silme
@app.route('/admin/kategoriler/zorla-sil/<int:category_id>', methods=['POST'])
@login_required
def admin_force_delete_category(category_id):
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    print(f"=== KATEGORİ ZORLA SİLME BAŞLADI: {category_id} ===")
    
    conn = get_db_connection()
    
    # Kategori var mı kontrol et
    category = conn.execute('SELECT * FROM categories WHERE id = ?', (category_id,)).fetchone()
    if not category:
        print("Kategori bulunamadı")
        flash('Kategori bulunamadı!', 'error')
        conn.close()
        return redirect(url_for('admin_categories'))
    
    # Bu kategorideki ürünleri sil
    products_count = conn.execute('SELECT COUNT(*) as count FROM products WHERE category_id = ?', (category_id,)).fetchone()['count']
    if products_count > 0:
        print(f"Kategorideki {products_count} ürün siliniyor")
        conn.execute('DELETE FROM products WHERE category_id = ?', (category_id,))
    
    # Alt kategorileri ana kategori yap
    conn.execute('UPDATE categories SET parent_id = NULL WHERE parent_id = ?', (category_id,))
    
    # Kategoriyi sil
    conn.execute('DELETE FROM categories WHERE id = ?', (category_id,))
    conn.commit()
    conn.close()
    
    print(f"=== KATEGORİ VE {products_count} ÜRÜN BAŞARIYLA SİLİNDİ ===")
    flash(f'Kategori ve {products_count} ürün başarıyla silindi!', 'success')
    return redirect(url_for('admin_categories'))

# Admin - Müşteri Yönetimi
@app.route('/admin/musteriler')
@login_required
def admin_customers():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    
    # Müşteri listesi (kayıtlı kullanıcılar)
    customers = conn.execute('''
        SELECT u.*, 
               COUNT(o.id) as order_count,
               COALESCE(SUM(o.total_amount), 0) as total_spent,
               MAX(o.created_at) as last_order_date
        FROM users u
        LEFT JOIN orders o ON u.id = o.user_id
        WHERE u.is_admin = 0
        GROUP BY u.id
        ORDER BY u.created_at DESC
    ''').fetchall()
    
    # Ziyaretçi listesi (kayıt olmayan kullanıcılar)
    visitors = conn.execute('''
        SELECT 
            ip_address as username,
            'gmail' as email,
            'Ziyaretçi' as first_name,
            '' as last_name,
            ip_address,
            0 as order_count,
            0 as total_spent,
            NULL as last_order_date,
            first_visit as created_at,
            visit_count,
            last_visit,
            page_visited
        FROM visitors
        ORDER BY last_visit DESC
    ''').fetchall()
    
    # Tüm kullanıcıları birleştir
    all_customers = list(customers) + list(visitors)
    
    # İstatistikler
    stats = {
        'total_customers': len(customers),
        'total_visitors': len(visitors),
        'total_users': len(all_customers),
        'active_customers': len([c for c in customers if c['order_count'] > 0]),
        'total_revenue': sum(c['total_spent'] for c in customers),
        'new_customers_this_month': len([c for c in customers if c['created_at'] and c['created_at'][:7] == datetime.now().strftime('%Y-%m')])
    }
    
    conn.close()
    
    return render_template('admin/customers.html', customers=all_customers, visitors=visitors, stats=stats)

# Admin - Sipariş Yönetimi
@app.route('/admin/siparisler')
@login_required
def admin_orders():
    if not current_user.is_admin:
        flash('Bu sayfaya erişim yetkiniz yok!', 'error')
        return redirect(url_for('index'))
    
    conn = get_db_connection()
    orders = conn.execute('''
        SELECT o.*, u.first_name, u.last_name 
        FROM orders o 
        JOIN users u ON o.user_id = u.id 
        ORDER BY o.created_at DESC
    ''').fetchall()
    conn.close()
    
    return render_template('admin/orders.html', orders=orders)

# API Endpoints
@app.route('/api/cart/count')
def api_cart_count():
    # Kullanıcı giriş yapmamışsa 0 döndür
    if not current_user.is_authenticated:
        return jsonify({'count': 0})
    
    # Demo için basit sayı döndür
    if current_user.username in ['admin', 'test']:
        return jsonify({'count': 0})
    
    conn = get_db_connection()
    count = conn.execute('SELECT COUNT(*) as count FROM cart_items WHERE user_id = ?', (current_user.id,)).fetchone()['count']
    conn.close()
    return jsonify({'count': count})

@app.route('/api/user/check')
@login_required
def api_user_check():
    has_address = bool(current_user.address)
    return jsonify({'has_address': has_address})

if __name__ == '__main__':
    init_db()
    # Hosting ortamında port environment variable'dan alınır
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'
    app.run(debug=debug, host='0.0.0.0', port=port)
