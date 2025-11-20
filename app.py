from flask import Flask, render_template, flash, session, request, jsonify, redirect, url_for
from flask_login import LoginManager, current_user
from config import Config
from models import db, User, Video
from routes.auth import auth_bp
from routes.videos import videos_bp
from routes.comments import comments_bp
from routes.search import search_bp
from routes.likes import likes_bp
from routes.playlists import playlists_bp
from routes.api import api_bp
import os
from sqlalchemy import func
import random
from werkzeug.utils import secure_filename
import time
import json

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = 'your-secret-key-here'

# إعداد مجلدات التحميل
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['THUMBNAIL_FOLDER'] = 'static/thumbnails'
app.config['PROFILE_FOLDER'] = 'static/profiles'

# إنشاء المجلدات المطلوبة
folders = [
    app.config['UPLOAD_FOLDER'],
    app.config['THUMBNAIL_FOLDER'], 
    app.config['PROFILE_FOLDER']
]
for folder in folders:
    os.makedirs(folder, exist_ok=True)

# تهيئة قاعدة البيانات
db.init_app(app)

# دالة البانر (نقلناها من channel.py)
def get_banner_style(banner_color):
    gradients = {
        'gradient-purple': 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)',
        'gradient-pink': 'linear-gradient(135deg, #f093fb 0%, #f5576c 100%)',
        'gradient-blue': 'linear-gradient(135deg, #4facfe 0%, #00f2fe 100%)',
        'gradient-green': 'linear-gradient(135deg, #43e97b 0%, #38f9d7 100%)',
        'gradient-orange': 'linear-gradient(135deg, #fa709a 0%, #fee140 100%)'
    }
    return gradients.get(banner_color, 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)')

# دالة مساعدة للحصول على إعدادات القناة
def get_channel_settings(user_id):
    user = User.query.get(user_id)
    if user:
        return {
            'bio': user.bio or '',
            'banner_color': user.banner_color or 'gradient-purple',
            'social_links': user.social_links or '',
            'custom_banner': user.custom_banner or ''
        }
    return {
        'bio': '',
        'banner_color': 'gradient-purple',
        'social_links': '',
        'custom_banner': ''
    }

@app.context_processor
def utility_processor():
    def get_user_channel_settings(user_id):
        return get_channel_settings(user_id)
    return dict(get_user_channel_settings=get_user_channel_settings, get_banner_style=get_banner_style)

# إعداد Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'يجب تسجيل الدخول للوصول إلى هذه الصفحة'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# تسجيل الـ blueprints (بعد تعريف كل الدوال)
from routes.channel import channel_bp  # استيراد هنا علشان نتجنب circular import

app.register_blueprint(auth_bp)
app.register_blueprint(videos_bp)
app.register_blueprint(comments_bp)
app.register_blueprint(channel_bp, url_prefix='/channel')  # سجل الـ channel_bp
app.register_blueprint(search_bp)
app.register_blueprint(likes_bp)
app.register_blueprint(playlists_bp)
app.register_blueprint(api_bp)

@app.route('/')
def index():
    from sqlalchemy import func
    
    # أحدث الفيديوهات
    latest_videos = Video.query.order_by(Video.upload_date.desc()).limit(6).all()
    
    # الفيديوهات الرائجة
    trending_videos = Video.query.order_by(Video.views.desc()).limit(6).all()
    
    # فيديوهات مميزة
    featured_videos = Video.query.order_by(Video.views.desc()).limit(8).all()
    
    # إحصائيات المنصة
    total_videos = Video.query.count()
    total_views = db.session.query(func.sum(Video.views)).scalar() or 0
    total_users = User.query.count()
    total_channels = db.session.query(User).filter(User.videos.any()).count()
    
    return render_template('index.html',
                         latest_videos=latest_videos,
                         trending_videos=trending_videos,
                         featured_videos=featured_videos,
                         total_videos=total_videos,
                         total_views=total_views,
                         total_users=total_users,
                         total_channels=total_channels)

# إضافة endpoints للصفحات المفقودة
@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/terms')
def terms():
    return render_template('terms.html')

@app.route('/privacy')
def privacy():
    return render_template('privacy.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500

@app.route('/videos/edit/<int:video_id>')
def edit_video(video_id):
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    
    video = Video.query.get_or_404(video_id)
    
    if video.user_id != current_user.id:
        flash('ليس لديك صلاحية لتعديل هذا الفيديو', 'error')
        return redirect(url_for('videos.watch', video_id=video_id))
    
    return render_template('edit_video.html', video=video)

@app.route('/videos/update/<int:video_id>', methods=['POST'])
def update_video(video_id):
    if not current_user.is_authenticated:
        flash('يجب تسجيل الدخول أولاً', 'error')
        return redirect(url_for('auth.login'))
    
    video = Video.query.get_or_404(video_id)
    
    if video.user_id != current_user.id:
        flash('ليس لديك صلاحية لتعديل هذا الفيديو', 'error')
        return redirect(url_for('videos.watch', video_id=video_id))
    
    title = request.form.get('title')
    description = request.form.get('description')
    
    if title and title.strip():
        video.title = title.strip()
    
    if description:
        video.description = description.strip()
    
    if 'thumbnail' in request.files:
        thumbnail = request.files['thumbnail']
        if thumbnail and thumbnail.filename != '':
            if thumbnail.content_type.startswith('image/'):
                filename = secure_filename(thumbnail.filename)
                filename = f"{int(time.time())}_{filename}"
                thumbnail_path = os.path.join(app.config['THUMBNAIL_FOLDER'], filename)
                thumbnail.save(thumbnail_path)
                video.thumbnail = filename
                flash('تم تحديث الصورة المصغرة بنجاح', 'success')
            else:
                flash('الملف المرفوع ليس صورة', 'error')
    
    try:
        db.session.commit()
        flash('تم تحديث الفيديو بنجاح', 'success')
        return redirect(url_for('videos.watch', video_id=video_id))
    
    except Exception as e:
        db.session.rollback()
        flash('حدث خطأ أثناء تحديث الفيديو', 'error')
        return redirect(url_for('edit_video', video_id=video_id))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        print("=" * 50)
        print("🎬 تم تشغيل يوتيوب كلون بنجاح!")
        print("📁 مجلد الصور المصغرة:", app.config['THUMBNAIL_FOLDER'])
        print("📁 مجلد الملفات:", app.config['UPLOAD_FOLDER'])
        print("📁 مجلد الصور الشخصية:", app.config['PROFILE_FOLDER'])
        print("🌐 رابط التطبيق: http://localhost:5000")
        print("=" * 50)
        app.run(debug=True, host='0.0.0.0', port=5000)