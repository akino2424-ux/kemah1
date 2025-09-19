#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WSGI Entry Point for Kemah Doğal Ürünler Pazarı
Bu dosya hosting sağlayıcıları için WSGI uygulamasını tanımlar.
"""

import os
import sys

# Proje dizinini Python path'ine ekle
project_dir = os.path.dirname(os.path.abspath(__file__))
if project_dir not in sys.path:
    sys.path.insert(0, project_dir)

# Flask uygulamasını import et
from app import app as application

# Gerekli klasörleri oluştur
os.makedirs('static/uploads', exist_ok=True)

# Veritabanını başlat
try:
    from app import init_db
    init_db()
    print("Veritabanı başarıyla başlatıldı!")
except Exception as e:
    print(f"Veritabanı başlatma hatası: {e}")

if __name__ == "__main__":
    application.run()
