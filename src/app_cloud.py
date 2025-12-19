import sys
import os

# Add project root and src to the Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src_path = os.path.join(project_root, 'src')
sys.path.insert(0, project_root)
# No need to add src_path to itself, but this ensures scripts/ can find it
if src_path not in sys.path:
    sys.path.insert(0, src_path)

from flask import Flask, render_template, request, redirect, url_for, flash
from flask_migrate import Migrate
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_wtf import CSRFProtect
from flask_talisman import Talisman
from datetime import datetime, timedelta
import logging
from extensions import db
from config import config_by_name

# Initialize extensions
migrate = Migrate()
login_manager = LoginManager()
csrf = CSRFProtect()

# Configure basic logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('flask_app.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def create_app():
    config_name = os.getenv('FLASK_ENV', 'development')
    app = Flask(__name__, static_folder='static', static_url_path='/static')
    app.config.from_object(config_by_name[config_name])
    
    # Allow cross-origin requests
    @app.after_request
    def after_request(response):
        allowed_origins = app.config['CORS_ALLOWED_ORIGINS'].split(',')
        origin = request.headers.get('Origin')
        if origin in allowed_origins:
            response.headers.add('Access-Control-Allow-Origin', origin)
        response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization')
        response.headers.add('Access-Control-Allow-Methods', 'GET,PUT,POST,DELETE')
        return response
    
    # Initialize extensions with app
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    
    # 设置增强日志记录用于调试阿里云问题
    try:
        from logging_config import setup_enhanced_logging, log_request_info, log_database_operations
        setup_enhanced_logging(app)
        log_request_info(app)
        log_database_operations(app)
        app.logger.info("增强日志配置已启用 - 用于阿里云问题诊断")
    except Exception as e:
        app.logger.error(f"增强日志配置失败: {e}")
        app.logger.info("继续使用基础日志配置")
    
    # Enable CSRF protection (only if enabled)
    if app.config['WTF_CSRF_ENABLED']:
        csrf.init_app(app)
    else:
        logger.info("CSRF protection disabled for development")
    
    # Import models
    from models import Teacher, Student, Classroom, Schedule, RepeatRule, Subject, TeacherAvailability, User
    
    # Setup login manager
    @login_manager.user_loader
    def load_user(user_id):
        try:
            return db.session.get(User, int(user_id))
        except Exception as e:
            logger.error(f"Error loading user {user_id}: {str(e)}")
            return None
    
    login_manager.login_view = 'auth.login'

    @login_manager.unauthorized_handler
    def unauthorized():
        # This is a more robust way to handle unauthenticated access,
        # especially for test clients.
        return redirect(url_for('auth.login'))
    
    # Register blueprints
    from routes.auth import auth_bp
    app.register_blueprint(auth_bp)
    
    # Import and register main routes blueprint
    from routes.main import main_bp, api_bp
    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp)
    
    # Import and register schedule API blueprint
    from routes.schedule_api import schedule_api_bp
    app.register_blueprint(schedule_api_bp)

    # Import and register class session API blueprint
    from routes.class_session_api import class_session_api_bp
    app.register_blueprint(class_session_api_bp)
    
    # Import and register Excel import blueprint
    from routes.excel_import import excel_import_bp
    app.register_blueprint(excel_import_bp)
    
    # Import and register course plan management blueprint
    from routes.course_plan_management import course_plan_bp
    app.register_blueprint(course_plan_bp)
    
    # Import and register payment analytics blueprint
    from routes.payment_analytics import payment_analytics_bp
    app.register_blueprint(payment_analytics_bp)
    
    # Import and register retention analytics blueprint
    from routes.retention_analytics import retention_analytics_bp
    app.register_blueprint(retention_analytics_bp)

    # Register CLI commands (commented out since scripts.manage was deleted)
    # from scripts.manage import register_commands
    # register_commands(app)

    # Make config available in templates and provide csrf_token function
    @app.context_processor
    def inject_config():
        def csrf_token():
            if app.config.get('WTF_CSRF_ENABLED', True):
                from flask_wtf.csrf import generate_csrf
                return generate_csrf()
            return ''
        return dict(config=app.config, csrf_token=csrf_token)

    # Start the weekly scheduler
    try:
        from services.weekly_scheduler import init_weekly_scheduler, start_weekly_scheduler
        init_weekly_scheduler(app)
        start_weekly_scheduler()
        logger.info("Weekly scheduler has been started.")
    except Exception as e:
        logger.error(f"Failed to start weekly scheduler: {str(e)}")
    
    # Database error handler
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        logger.error(f"Internal server error: {str(error)}")
        return render_template('error.html', error="Internal server error"), 500
    
    return app

app = create_app()

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    
    # 获取端口（云平台通常会设置PORT环境变量）
    port = int(os.environ.get('PORT', 5001))
    debug = os.environ.get('FLASK_ENV', 'development') == 'development'
    
    if debug:
        print(f"Server is running at http://127.0.0.1:{port}")
        print("Press Ctrl+C to stop the server")
    
    app.run(debug=debug, host='0.0.0.0', port=port)
