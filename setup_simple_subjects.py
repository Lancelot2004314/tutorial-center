#!/usr/bin/env python3
"""
简化科目设置 - 直接在科目名称中显示课时长度
"""

import sys
sys.path.insert(0, "src")
from models import Subject
from extensions import db
from app_cloud import create_app

def setup_simple_subjects():
    """设置简化的科目配置"""
    app = create_app()
    with app.app_context():
        print("=== 设置简化科目配置 ===")
        
        # 删除所有现有科目
        print("\n1. 清理现有科目...")
        Subject.query.delete()
        
        # 创建简化的科目配置
        subjects_config = [
            # 数学必修
            ("数学必修(1.5课时)", None, 1.5, "小学1-6年级和初中F1-F3数学 - 1.5小时/课时"),
            ("数学必修(2课时)", None, 2.0, "高中F4-F6数学 - 2小时/课时"),
            
            # 数学延伸 - 固定2课时
            ("數學延伸M1(2课时)", None, 2.0, "高中数学延伸M1 - 2小时/课时"),
            ("數學延伸M2(2课时)", None, 2.0, "高中数学延伸M2 - 2小时/课时"),
            
            # 奥数
            ("奧數(1.5课时)", None, 1.5, "小学1-6年级和初中F1-F3奥数 - 1.5小时/课时"),
            ("奧數(2课时)", None, 2.0, "高中F4-F6奥数 - 2小时/课时"),
            
            # 英文
            ("英文(1.5课时)", None, 1.5, "小学1-6年级和初中F1-F3英文 - 1.5小时/课时"),
            ("英文(2课时)", None, 2.0, "高中F4-F6英文 - 2小时/课时"),
            
            # 中文
            ("中文(1.5课时)", None, 1.5, "小学1-6年级和初中F1-F3中文 - 1.5小时/课时"),
            ("中文(2课时)", None, 2.0, "高中F4-F6中文 - 2小时/课时"),
            
            # 科学 - 固定1.5课时
            ("科學(1.5课时)", None, 1.5, "科学课程 - 1.5小时/课时"),
            
            # 物理
            ("物理(1.5课时)", None, 1.5, "初中F1-F3物理 - 1.5小时/课时"),
            ("物理(2课时)", None, 2.0, "高中F4-F6物理 - 2小时/课时"),
            
            # 化学
            ("化学(1.5课时)", None, 1.5, "初中F1-F3化学 - 1.5小时/课时"),
            ("化学(2课时)", None, 2.0, "高中F4-F6化学 - 2小时/课时"),
            
            # 生物
            ("生物(1.5课时)", None, 1.5, "初中F1-F3生物 - 1.5小时/课时"),
            ("生物(2课时)", None, 2.0, "高中F4-F6生物 - 2小时/课时"),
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
            print(f"  创建: {name}")
        
        try:
            db.session.commit()
            print(f"\n✅ 成功创建 {len(subjects_config)} 个科目配置！")
            
            # 显示最终结果
            print(f"\n=== 科目配置完成 ===")
            subjects = Subject.query.all()
            print("可选科目列表:")
            for i, subject in enumerate(subjects, 1):
                print(f"  {i:2d}. {subject.name}")
                
        except Exception as e:
            db.session.rollback()
            print(f"❌ 创建科目失败: {str(e)}")

if __name__ == "__main__":
    setup_simple_subjects()
