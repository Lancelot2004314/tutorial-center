"""
Excel文件导入服务 - 处理排课表和学员报读资料的导入
"""
import pandas as pd
import os
from datetime import datetime
from typing import Dict, List, Tuple, Any
from werkzeug.utils import secure_filename
from sqlalchemy.exc import IntegrityError

from extensions import db
from models.course_plan import CoursePlan, ScheduleTemplate
from models.student_enrollment import StudentEnrollment, PaymentRecord, SubjectPricing
from models.student import Student
from models.subject import Subject

class ExcelImportService:
    """Excel导入服务类"""
    
    ALLOWED_EXTENSIONS = {'xlsx', 'xls'}
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    def __init__(self):
        self.upload_folder = 'src/static/uploads'
        self.ensure_upload_folder()
    
    def ensure_upload_folder(self):
        """确保上传文件夹存在"""
        if not os.path.exists(self.upload_folder):
            os.makedirs(self.upload_folder, exist_ok=True)
    
    def allowed_file(self, filename: str) -> bool:
        """检查文件类型是否允许"""
        return '.' in filename and \
               filename.rsplit('.', 1)[1].lower() in self.ALLOWED_EXTENSIONS
    
    def save_uploaded_file(self, file, prefix: str = '') -> str:
        """保存上传的文件"""
        if file and self.allowed_file(file.filename):
            # 生成安全的文件名
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            filename = secure_filename(file.filename)
            safe_filename = f"{prefix}_{timestamp}_{filename}"
            file_path = os.path.join(self.upload_folder, safe_filename)
            
            # 保存文件
            file.save(file_path)
            return file_path
        return None
    
    def preview_excel_data(self, file_path: str, sheet_name: str = None, max_rows: int = 20) -> Dict[str, Any]:
        """预览Excel文件数据"""
        try:
            # 读取Excel文件
            if sheet_name:
                df = pd.read_excel(file_path, sheet_name=sheet_name)
            else:
                df = pd.read_excel(file_path)
            
            # 基本信息
            info = {
                'total_rows': len(df),
                'total_columns': len(df.columns),
                'columns': list(df.columns),
                'data_types': df.dtypes.to_dict(),
                'preview_data': df.head(max_rows).to_dict('records'),
                'has_empty_rows': df.isnull().all(axis=1).sum(),
                'sheet_names': pd.ExcelFile(file_path).sheet_names
            }
            
            return {'success': True, 'data': info}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def import_course_plan_data(self, file_path: str, template_name: str = None) -> Dict[str, Any]:
        """导入排课计划数据"""
        try:
            # 读取Excel文件
            df = pd.read_excel(file_path)
            
            # 清理数据
            df = df.fillna('')  # 填充空值
            
            # 创建排课模板
            template = None
            if template_name:
                template = ScheduleTemplate(
                    template_name=template_name,
                    description=f"从Excel导入: {os.path.basename(file_path)}",
                    created_at=datetime.utcnow()
                )
                db.session.add(template)
                db.session.flush()  # 获取ID
            
            success_count = 0
            error_records = []
            
            for index, row in df.iterrows():
                try:
                    # 映射Excel列到数据库字段
                    course_plan = CoursePlan(
                        grade_range=str(row.get('年级', '')),
                        subject_name=str(row.get('科目', '')),
                        weekdays=str(row.get('星期', '')),
                        time_slots=str(row.get('時間', '')),
                        teachers=str(row.get('教師', '')),
                        weekly_frequency=int(row.get('週課次', 1)),
                        duration_per_class=str(row.get('每節課時長', '1hr')),
                        classroom_code=str(row.get('使用課室', '')),
                        class_size=int(row.get('班級人數', 0)),
                        is_active=True,
                        created_at=datetime.utcnow(),
                        created_by='Excel导入'
                    )
                    
                    db.session.add(course_plan)
                    success_count += 1
                    
                except Exception as e:
                    error_records.append({
                        'row': index + 1,
                        'error': str(e),
                        'data': row.to_dict()
                    })
            
            if error_records:
                # 如果有错误，回滚事务
                db.session.rollback()
                return {
                    'success': False,
                    'error': f'导入失败，发现 {len(error_records)} 个错误记录',
                    'error_details': error_records
                }
            else:
                # 提交事务
                db.session.commit()
                return {
                    'success': True,
                    'message': f'成功导入 {success_count} 条排课计划记录',
                    'imported_count': success_count,
                    'template_id': template.id if template else None
                }
                
        except Exception as e:
            db.session.rollback()
            return {'success': False, 'error': f'导入失败: {str(e)}'}
    
    def import_student_enrollment_data(self, file_path: str) -> Dict[str, Any]:
        """导入学员报读资料数据"""
        try:
            # 读取Excel文件
            df = pd.read_excel(file_path)
            
            # 清理数据
            df = df.fillna('')
            
            success_count = 0
            error_records = []
            
            for index, row in df.iterrows():
                try:
                    # 映射Excel列到数据库字段
                    enrollment = StudentEnrollment(
                        sequence_number=str(row.get('序號', '')),
                        enrollment_month=str(row.get('月份', '')),
                        source=self._map_source(str(row.get('來源', ''))),
                        student_name=str(row.get('姓名', '')),
                        school_name=str(row.get('學校', '')),
                        grade_level=self._normalize_grade_level(str(row.get('年級', ''))),
                        enrolled_subjects=str(row.get('報名科目', '')),
                        contact_info=str(row.get('聯絡方式', '')),
                        notes=str(row.get('备注', '')),
                        follow_up_channel=str(row.get('跟进渠道', '')),
                        follow_up_details=str(row.get('跟进情况', '')),
                        follow_up_status='INITIAL',  # 默认状态
                        is_active=True,
                        created_at=datetime.utcnow(),
                        created_by='Excel导入'
                    )
                    
                    db.session.add(enrollment)
                    success_count += 1
                    
                except Exception as e:
                    error_records.append({
                        'row': index + 1,
                        'error': str(e),
                        'data': row.to_dict()
                    })
            
            if error_records:
                db.session.rollback()
                return {
                    'success': False,
                    'error': f'导入失败，发现 {len(error_records)} 个错误记录',
                    'error_details': error_records
                }
            else:
                db.session.commit()
                return {
                    'success': True,
                    'message': f'成功导入 {success_count} 条学员报名记录',
                    'imported_count': success_count
                }
                
        except Exception as e:
            db.session.rollback()
            return {'success': False, 'error': f'导入失败: {str(e)}'}
    
    def _map_source(self, source_str: str) -> str:
        """映射报名来源字符串到枚举值"""
        source_mapping = {
            '深圳校区协助': 'BRANCH_ASSIST',
            '线上报名': 'ONLINE',
            '朋友推荐': 'REFERRAL',
            '直接来访': 'DIRECT'
        }
        return source_mapping.get(source_str, 'OTHER')

    def _normalize_grade_level(self, grade_str: str) -> str:
        """标准化年级字符串为标准格式"""
        if not grade_str or grade_str.strip() == '':
            return ''

        # 年级映射字典
        grade_mapping = {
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

        # 清理输入：去除空格，转小写
        clean_grade = grade_str.strip().lower()

        # 尝试映射
        standardized_grade = grade_mapping.get(clean_grade) or grade_mapping.get(grade_str.strip())

        # 如果无法映射，返回原值（用于报告无法映射的记录）
        return standardized_grade if standardized_grade else grade_str.strip()
    
    def generate_sample_template(self, template_type: str) -> str:
        """生成示例模板文件"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        if template_type == 'course_plan':
            # 排课计划模板
            sample_data = {
                '年级': ['小一至小六', '中一至中三', '中四至中六'],
                '科目': ['小學數學', '必修數學', '物理'],
                '星期': ['週一至週五', '週六至週日', '週一至週五'],
                '時間': ['4:00-5:30;6:00-7:30', '10:30-7:00', '4:00-6:00;6:00-8:00'],
                '教師': ['陳欣怡', 'Edward', 'Edward'],
                '週課次': [1, 2, 2],
                '每節課時長': ['1.5hr', '1.5hr', '2hr'],
                '使用課室': ['E', 'D', 'D'],
                '班級人數': [4, 6, 6]
            }
            filename = f'course_plan_template_{timestamp}.xlsx'
            
        elif template_type == 'student_enrollment':
            # 学员报名模板
            sample_data = {
                '序號': [1, 2, 3],
                '月份': ['5月', '6月', '7月'],
                '來源': ['深圳校区协助', '线上报名', '朋友推荐'],
                '姓名': ['张三', '李四', '王五'],
                '學校': ['XX中学', 'YY小学', 'ZZ高中'],
                '年級': ['中1', '小5', '中3'],
                '報名科目': ['数学', '英语', '物理'],
                '聯絡方式': ['13800138000', 'wechat123', '13900139000'],
                '备注': ['试课安排', '暑期班', '长期班'],
                '跟进渠道': ['电话', '微信', '面谈'],
                '跟进情况': ['待试课', '已报名', '考虑中']
            }
            filename = f'student_enrollment_template_{timestamp}.xlsx'
        else:
            raise ValueError(f"Unknown template type: {template_type}")
        
        # 创建DataFrame并保存
        df = pd.DataFrame(sample_data)
        file_path = os.path.join(self.upload_folder, filename)
        df.to_excel(file_path, index=False)
        
        return file_path
    
    def validate_excel_structure(self, file_path: str, expected_type: str) -> Dict[str, Any]:
        """验证Excel文件结构"""
        try:
            df = pd.read_excel(file_path)
            
            if expected_type == 'course_plan':
                required_columns = ['年级', '科目', '星期', '時間', '教師', '週課次', '每節課時長', '使用課室', '班級人數']
            elif expected_type == 'student_enrollment':
                required_columns = ['序號', '月份', '姓名', '學校', '年級', '報名科目', '聯絡方式']
            else:
                return {'success': False, 'error': '未知的文件类型'}
            
            missing_columns = [col for col in required_columns if col not in df.columns]
            extra_columns = [col for col in df.columns if col not in required_columns]
            
            validation_result = {
                'success': len(missing_columns) == 0,
                'required_columns': required_columns,
                'missing_columns': missing_columns,
                'extra_columns': extra_columns,
                'total_rows': len(df),
                'empty_rows': df.isnull().all(axis=1).sum()
            }
            
            return validation_result
            
        except Exception as e:
            return {'success': False, 'error': f'文件验证失败: {str(e)}'}

# 创建全局实例
excel_import_service = ExcelImportService()
