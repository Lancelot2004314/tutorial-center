from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, SubmitField, SelectField, DateTimeField, BooleanField, DateField, SelectMultipleField
from wtforms.validators import DataRequired, Length, Optional, ValidationError
from wtforms.widgets import ListWidget, CheckboxInput
from config import config_by_name

class LoginForm(FlaskForm):
    username = StringField('用户名', validators=[DataRequired(), Length(min=3, max=20)])
    password = PasswordField('密码', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('登录')

def coerce_student_id(value):
    """Custom coercion function for student_id that handles empty strings"""
    if value == '' or value is None:
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        return None

class ScheduleForm(FlaskForm):
    teacher_id = SelectField('教师', coerce=int, validators=[DataRequired()], choices=[])
    student_ids = SelectMultipleField('学生 (可选择多个)', coerce=int, validators=[Optional()], choices=[],
                                     widget=ListWidget(prefix_label=False), option_widget=CheckboxInput())
    classroom_id = SelectField('教室', coerce=int, validators=[DataRequired()], choices=[])
    subject_id = SelectField('科目', coerce=int, validators=[DataRequired()], choices=[])
    is_trial = BooleanField('试听课 (1小时)')  # 试听课标记
    start_time = DateTimeField('开始时间', validators=[DataRequired()], format='%Y-%m-%dT%H:%M')
    end_time = DateTimeField('结束时间', validators=[DataRequired()], format='%Y-%m-%dT%H:%M')
    is_repeating = BooleanField('每周重复')
    repeat_days = SelectMultipleField('重复日期', coerce=int, choices=[
        (0, '周一'), (1, '周二'), (2, '周三'), (3, '周四'),
        (4, '周五'), (5, '周六'), (6, '周日')
    ])
    repeat_end = DateField('重复结束日期', validators=[Optional()], format='%Y-%m-%d')

class ClassSessionForm(FlaskForm):
    teacher_id = SelectField('教师', coerce=int, validators=[DataRequired()], choices=[])
    student_ids = SelectMultipleField('学生 (可选择多个)', coerce=int, validators=[DataRequired()], choices=[],
                                     widget=ListWidget(prefix_label=False), option_widget=CheckboxInput())
    classroom_id = SelectField('教室', coerce=int, validators=[DataRequired()], choices=[])
    subject_id = SelectField('科目', coerce=int, validators=[DataRequired()], choices=[])
    start_time = DateTimeField('开始时间', validators=[DataRequired()], format='%Y-%m-%dT%H:%M')
    end_time = DateTimeField('结束时间', validators=[DataRequired()], format='%Y-%m-%dT%H:%M')
    is_repeating = BooleanField('每周重复')
    repeat_days = SelectMultipleField('重复日期', coerce=int, choices=[
        (0, '周一'), (1, '周二'), (2, '周三'), (3, '周四'),
        (4, '周五'), (5, '周六'), (6, '周日')
    ])
    repeat_end_date = DateField('重复结束日期', validators=[Optional()], format='%Y-%m-%d')
    max_students = SelectField('最大学生数', coerce=int, choices=[(i, str(i)) for i in range(1, 51)], default=20)
    priority = SelectField('优先级', coerce=int, choices=[(1, '低'), (2, '中'), (3, '高')], default=1)
    notes = StringField('备注', validators=[Optional(), Length(max=500)])
    fee = StringField('费用', validators=[Optional()], render_kw={"placeholder": "可选，课程费用"})


class StudentForm(FlaskForm):
    """学生表单 - 年级字段使用标准化选择"""
    name = StringField('姓名', validators=[DataRequired(), Length(min=1, max=100)])
    grade_level = SelectField('年级', choices=config_by_name['development'].GRADE_LEVELS, validators=[Optional()],
                             render_kw={"placeholder": "请选择年级"})
    school = StringField('学校', validators=[Optional(), Length(max=100)])
    contact = StringField('联系方式', validators=[Optional(), Length(max=100)])
    submit = SubmitField('保存')

    def validate_grade_level(self, field):
        """验证年级是否为标准值"""
        if field.data and field.data not in [choice[0] for choice in config_by_name['development'].GRADE_LEVELS]:
            raise ValidationError('年级必须是标准值之一')  # 虽然前端限制了，但作为额外验证

