"""
Excel导入功能的路由
"""
from flask import Blueprint, render_template, request, jsonify, flash, redirect, url_for, send_file
from werkzeug.utils import secure_filename
import os
from datetime import datetime

from services.excel_import_service import excel_import_service
from extensions import db

excel_import_bp = Blueprint('excel_import', __name__, url_prefix='/excel')

@excel_import_bp.route('/import', methods=['GET'])
def import_page():
    """Excel导入主页面"""
    return render_template('excel_import.html')

@excel_import_bp.route('/upload', methods=['POST'])
def upload_file():
    """上传Excel文件"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': '没有选择文件'})
        
        file = request.files['file']
        file_type = request.form.get('file_type', 'course_plan')
        
        if file.filename == '':
            return jsonify({'success': False, 'error': '没有选择文件'})
        
        if not excel_import_service.allowed_file(file.filename):
            return jsonify({'success': False, 'error': '文件格式不支持，请上传.xlsx或.xls文件'})
        
        # 保存文件
        file_path = excel_import_service.save_uploaded_file(file, prefix=file_type)
        
        if not file_path:
            return jsonify({'success': False, 'error': '文件保存失败'})
        
        # 预览数据
        preview_result = excel_import_service.preview_excel_data(file_path, max_rows=10)
        
        if preview_result['success']:
            # 验证文件结构
            validation_result = excel_import_service.validate_excel_structure(file_path, file_type)
            
            return jsonify({
                'success': True,
                'file_path': file_path,
                'file_type': file_type,
                'preview': preview_result['data'],
                'validation': validation_result
            })
        else:
            return jsonify({'success': False, 'error': preview_result['error']})
            
    except Exception as e:
        return jsonify({'success': False, 'error': f'上传失败: {str(e)}'})

@excel_import_bp.route('/preview', methods=['POST'])
def preview_data():
    """预览Excel数据"""
    try:
        file_path = request.json.get('file_path')
        sheet_name = request.json.get('sheet_name')
        max_rows = request.json.get('max_rows', 20)
        
        if not file_path or not os.path.exists(file_path):
            return jsonify({'success': False, 'error': '文件不存在'})
        
        result = excel_import_service.preview_excel_data(file_path, sheet_name, max_rows)
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'预览失败: {str(e)}'})

@excel_import_bp.route('/import_data', methods=['POST'])
def import_data():
    """执行数据导入"""
    try:
        file_path = request.json.get('file_path')
        file_type = request.json.get('file_type')
        template_name = request.json.get('template_name', '')
        
        if not file_path or not os.path.exists(file_path):
            return jsonify({'success': False, 'error': '文件不存在'})
        
        # 根据文件类型执行相应的导入
        if file_type == 'course_plan':
            result = excel_import_service.import_course_plan_data(file_path, template_name)
        elif file_type == 'student_enrollment':
            result = excel_import_service.import_student_enrollment_data(file_path)
        else:
            return jsonify({'success': False, 'error': '未知的文件类型'})
        
        # 导入完成后删除临时文件
        try:
            os.remove(file_path)
        except:
            pass  # 忽略删除失败
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'导入失败: {str(e)}'})

@excel_import_bp.route('/download_template/<template_type>')
def download_template(template_type):
    """下载示例模板"""
    try:
        if template_type not in ['course_plan', 'student_enrollment']:
            return jsonify({'success': False, 'error': '未知的模板类型'})
        
        file_path = excel_import_service.generate_sample_template(template_type)
        
        # 生成下载文件名
        if template_type == 'course_plan':
            download_name = f'排课计划模板_{datetime.now().strftime("%Y%m%d")}.xlsx'
        else:
            download_name = f'学员报名模板_{datetime.now().strftime("%Y%m%d")}.xlsx'
        
        return send_file(
            file_path,
            as_attachment=True,
            download_name=download_name,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        flash(f'模板下载失败: {str(e)}', 'error')
        return redirect(url_for('excel_import.import_page'))

@excel_import_bp.route('/validate', methods=['POST'])
def validate_file():
    """验证Excel文件结构"""
    try:
        file_path = request.json.get('file_path')
        file_type = request.json.get('file_type')
        
        if not file_path or not os.path.exists(file_path):
            return jsonify({'success': False, 'error': '文件不存在'})
        
        result = excel_import_service.validate_excel_structure(file_path, file_type)
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'验证失败: {str(e)}'})

@excel_import_bp.route('/import_history')
def import_history():
    """查看导入历史"""
    try:
        # 这里可以添加导入历史记录的查询逻辑
        # 暂时返回空列表
        history = []
        return render_template('import_history.html', history=history)
        
    except Exception as e:
        flash(f'查询导入历史失败: {str(e)}', 'error')
        return redirect(url_for('excel_import.import_page'))
