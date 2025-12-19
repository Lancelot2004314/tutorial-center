#!/usr/bin/env python3
"""
设置阿里云科目配置
根据用户要求创建正确的科目和课时长度
"""

import sys
sys.path.insert(0, "src")
from models import Subject
from extensions import db
from app_cloud import create_app

def setup_subjects():
    """设置科目配置"""
    app = create_app()
    with app.app_context():
        print("=== 设置阿里云科目配置 ===")
        
        # 删除所有现有科目
        print("\n1. 清理现有科目...")
        Subject.query.delete()
        
        # 创建新的科目配置（简化版本，基于科目基础名称）
        subjects_config = [
            # 数学类
            ("数学必修", None, 1.5, "数学必修课程 - 小学初中1.5小时，高中2小时"),
            ("數學延伸M1", "senior_secondary", 2.0, "高中数学延伸M1"),
            ("數學延伸M2", "senior_secondary", 2.0, "高中数学延伸M2"),
            
            # 奥数
            ("奧數", None, 1.5, "奥数课程 - 小学初中1.5小时，高中2小时"),
            
            # 语言类
            ("英文", None, 1.5, "英语课程 - 小学初中1.5小时，高中2小时"),
            ("中文", None, 1.5, "中文课程 - 小学初中1.5小时，高中2小时"),
            
            # 科学类
            ("科學", None, 1.5, "科学课程 - 固定1.5小时"),
            ("物理", None, 1.5, "物理课程 - 初中1.5小时，高中2小时"),
            ("化学", None, 1.5, "化学课程 - 初中1.5小时，高中2小时"),
            ("生物", None, 1.5, "生物课程 - 初中1.5小时，高中2小时"),
        ]
        
        print("\n2. 创建新科目配置...")
        for name, grade_level, duration, description in subjects_config:
            subject = Subject(
                name=name,
                grade_level=grade_level,
                lesson_duration_hours=duration,
                description=description
            )
            db.session.add(subject)
            print(f"  创建: {name} - {duration}小时/课时 (动态计算)")
        
        try:
            db.session.commit()
            print(f"\n✅ 成功创建 {len(subjects_config)} 个科目配置！")
            
            # 显示最终结果
            print(f"\n=== 科目配置完成 ===")
            subjects = Subject.query.all()
            for subject in subjects:
                print(f"  {subject.name}: 基础{subject.lesson_duration_hours}小时/课时 (根据学生年级动态调整)")
                
        except Exception as e:
            db.session.rollback()
            print(f"❌ 创建科目失败: {str(e)}")

if __name__ == "__main__":
    setup_subjects()
