from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required
from extensions import db
from models.user import User
from werkzeug.security import generate_password_hash, check_password_hash
from forms import LoginForm
import logging

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        try:
            username = form.username.data
            password = form.password.data
            user = User.query.filter_by(username=username).first()
            
            if user and check_password_hash(user.password, password):
                login_user(user)
                flash('登录成功！', 'success')
                return redirect(url_for('main.index'))
            else:
                flash('用户名或密码错误！', 'danger')
        except Exception as e:
            logger.error(f"Login error: {str(e)}")
            flash('登录过程中发生错误，请重试！', 'danger')
    
    return render_template('login.html', form=form)

@auth_bp.route('/logout')
@login_required
def logout():
    try:
        logout_user()
        flash('您已成功登出！', 'success')
    except Exception as e:
        logger.error(f"Logout error: {str(e)}")
        flash('登出过程中发生错误！', 'danger')
    return redirect(url_for('main.index'))
