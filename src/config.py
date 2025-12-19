import os

class Config:
    """Base configuration."""
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-for-testing')
    # In production, ensure SECRET_KEY is properly set in environment variables
        
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    CORS_ALLOWED_ORIGINS = os.environ.get('CORS_ALLOWED_ORIGINS', 'http://127.0.0.1:5001,http://localhost:5001')
    
    # 管理员密码配置
    ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'Lancelot')
    ADMIN_SESSION_TIMEOUT = 7200  # 2小时，单位：秒

    # 课程创建策略配置
    REQUIRE_STUDENT_FOR_SCHEDULE = True  # 强制至少选择一名学生才能创建课程

    # 年级标准化配置
    GRADE_LEVELS = [
        ('小一', '小一'),
        ('小二', '小二'),
        ('小三', '小三'),
        ('小四', '小四'),
        ('小五', '小五'),
        ('小六', '小六'),
        ('中一', '中一'),
        ('中二', '中二'),
        ('中三', '中三'),
        ('中四', '中四'),
        ('中五', '中五'),
        ('中六', '中六')
    ]

    # 年级映射字典 - 用于标准化各种年级表示
    GRADE_MAPPING = {
        # 小学映射
        'p1': '小一', 'P1': '小一', 'primary1': '小一', '一年级': '小一',
        'p2': '小二', 'P2': '小二', 'primary2': '小二', '二年级': '小二',
        'p3': '小三', 'P3': '小三', 'primary3': '小三', '三年级': '小三',
        'p4': '小四', 'P4': '小四', 'primary4': '小四', '四年级': '小四',
        'p5': '小五', 'P5': '小五', 'primary5': '小五', '五年级': '小五',
        'p6': '小六', 'P6': '小六', 'primary6': '小六', '六年级': '小六',

        # 中学映射
        'f1': '中一', 'F1': '中一', 'form1': '中一', '初一': '中一', '中1': '中一', 's1': '中一', 'S1': '中一',
        'f2': '中二', 'F2': '中二', 'form2': '中二', '初二': '中二', '中2': '中二', 's2': '中二', 'S2': '中二',
        'f3': '中三', 'F3': '中三', 'form3': '中三', '初三': '中三', '中3': '中三', 's3': '中三', 'S3': '中三',
        'f4': '中四', 'F4': '中四', 'form4': '中四', '高一': '中四', '中4': '中四', 's4': '中四', 'S4': '中四',
        'f5': '中五', 'F5': '中五', 'form5': '中五', '高二': '中五', '中5': '中五', 's5': '中五', 'S5': '中五',
        'f6': '中六', 'F6': '中六', 'form6': '中六', '高三': '中六', '中6': '中六', 's6': '中六', 'S6': '中六',

        # 其他常见变体
        '一年级': '小一', '二年级': '小二', '三年级': '小三', '四年级': '小四', '五年级': '小五', '六年级': '小六',
        '初中一年级': '中一', '初中二年级': '中二', '初中三年级': '中三',
        '高中一年级': '中四', '高中二年级': '中五', '高中三年级': '中六',
        '小学一年级': '小一', '小学二年级': '小二', '小学三年级': '小三',
        '小学四年级': '小四', '小学五年级': '小五', '小学六年级': '小六',
    }

class DevelopmentConfig(Config):
    """Development configuration."""
    DEBUG = True
    basedir = os.path.abspath(os.path.dirname(__file__))
    db_path = os.path.join(basedir, 'instance', 'tutorial_center.db')
    SQLALCHEMY_DATABASE_URI = f'sqlite:///{db_path}'
    WTF_CSRF_ENABLED = False
    LOGIN_DISABLED = True

class ProductionConfig(Config):
    """Production configuration."""
    DEBUG = False

    # Alibaba Cloud RDS MySQL Configuration
    DB_HOST = os.environ.get('DB_HOST', 'rm-xxxxxx.mysql.rds.aliyuncs.com')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_NAME = os.environ.get('DB_NAME', 'tutorial_center')
    DB_USER = os.environ.get('DB_USER', 'tutorial_user')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')

    # Database URI construction for Alibaba Cloud RDS
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or os.environ.get('ALIYUN_RDS_URL') or f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}'

    # Alibaba Cloud specific settings
    CORS_ALLOWED_ORIGINS = os.environ.get('CORS_ALLOWED_ORIGINS', 'https://your-domain.com,http://localhost:5001')

    WTF_CSRF_ENABLED = True
    LOGIN_DISABLED = False

    # Session and security settings for production
    SECRET_KEY = os.environ.get('SECRET_KEY', 'your-production-secret-key-change-this')

    # Alibaba Cloud OSS for file storage (optional)
    OSS_ACCESS_KEY_ID = os.environ.get('OSS_ACCESS_KEY_ID')
    OSS_ACCESS_KEY_SECRET = os.environ.get('OSS_ACCESS_KEY_SECRET')
    OSS_BUCKET_NAME = os.environ.get('OSS_BUCKET_NAME')
    OSS_ENDPOINT = os.environ.get('OSS_ENDPOINT', 'oss-cn-hangzhou.aliyuncs.com')

    # Logging configuration for production
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = os.environ.get('LOG_FILE', '/var/log/tutorial_center/app.log')

config_by_name = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
} 