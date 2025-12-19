"""
增强的日志配置模块
用于为阿里云服务器问题诊断提供详细的日志记录
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from datetime import datetime

def setup_enhanced_logging(app):
    """为应用设置增强的日志记录"""
    
    # 确保日志目录存在
    log_dir = os.path.join(app.root_path, '..', 'logs')
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # 设置详细的日志格式
    detailed_formatter = logging.Formatter(
        '%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(funcName)s() - %(message)s'
    )
    
    # 设置应用级别的日志处理器
    app_handler = RotatingFileHandler(
        os.path.join(log_dir, 'app_detailed.log'), 
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    app_handler.setFormatter(detailed_formatter)
    app_handler.setLevel(logging.INFO)
    
    # 设置错误级别的日志处理器
    error_handler = RotatingFileHandler(
        os.path.join(log_dir, 'error_detailed.log'), 
        maxBytes=5*1024*1024,  # 5MB
        backupCount=3
    )
    error_handler.setFormatter(detailed_formatter)
    error_handler.setLevel(logging.ERROR)
    
    # 设置调试级别的日志处理器（仅在调试模式下）
    if app.debug:
        debug_handler = RotatingFileHandler(
            os.path.join(log_dir, 'debug_detailed.log'), 
            maxBytes=20*1024*1024,  # 20MB
            backupCount=2
        )
        debug_handler.setFormatter(detailed_formatter)
        debug_handler.setLevel(logging.DEBUG)
        app.logger.addHandler(debug_handler)
    
    # 添加处理器到应用日志器
    app.logger.addHandler(app_handler)
    app.logger.addHandler(error_handler)
    
    # 设置日志级别
    app.logger.setLevel(logging.INFO)
    
    # 记录启动信息
    app.logger.info("="*80)
    app.logger.info(f"应用启动 - 时间: {datetime.now().isoformat()}")
    app.logger.info(f"调试模式: {app.debug}")
    app.logger.info(f"日志目录: {log_dir}")
    app.logger.info("="*80)

def log_request_info(app):
    """记录请求信息的装饰器"""
    @app.before_request
    def before_request():
        from flask import request
        app.logger.info(f"[请求] {request.method} {request.url}")
        if request.method == 'POST':
            # 不记录敏感信息
            safe_data = {}
            for key, value in request.form.items():
                if 'password' not in key.lower() and 'token' not in key.lower():
                    safe_data[key] = value
            app.logger.info(f"[请求] POST数据: {safe_data}")
    
    @app.after_request
    def after_request(response):
        from flask import request
        app.logger.info(f"[响应] {request.method} {request.url} -> {response.status_code}")
        return response

def log_database_operations(app):
    """记录数据库操作"""
    from sqlalchemy import event
    from sqlalchemy.engine import Engine
    import time
    
    @event.listens_for(Engine, "before_cursor_execute")
    def before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        context._query_start_time = time.time()
        app.logger.debug(f"[数据库] 开始执行SQL: {statement[:200]}...")
    
    @event.listens_for(Engine, "after_cursor_execute")
    def after_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        total = time.time() - context._query_start_time
        app.logger.debug(f"[数据库] SQL执行完成，耗时: {total:.4f}秒")
        if total > 1.0:  # 慢查询警告
            app.logger.warning(f"[数据库] 慢查询检测: {total:.4f}秒 - {statement[:200]}...")
