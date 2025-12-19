#!/usr/bin/env python3
"""
年级标准化数据清洗脚本

此脚本用于标准化数据库中的学生年级字段，支持干运行和执行两种模式。

使用方法:
    python scripts/normalize_grade_levels.py --dry-run    # 预览模式
    python scripts/normalize_grade_levels.py --execute   # 执行模式

功能:
- 扫描所有学生记录的年级字段
- 使用映射字典标准化年级表示
- 生成无法映射记录的详细报告
- 支持干运行模式预览变更
- 支持执行模式应用变更
"""

import sys
import os
import csv
from datetime import datetime
from collections import Counter

# 添加项目根目录到Python路径
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from src.extensions import db
from src.models.student import Student
from src.config import GRADE_MAPPING

class GradeNormalizer:
    """年级标准化处理器"""

    def __init__(self):
        self.grade_mapping = GRADE_MAPPING
        self.stats = {
            'total_records': 0,
            'mapped_records': 0,
            'unmapped_records': 0,
            'already_standard': 0
        }
        self.unmapped_details = []
        self.changes_preview = []

    def normalize_grade(self, grade_str: str) -> tuple[str, bool]:
        """
        标准化单个年级字符串

        Returns:
            tuple: (标准化后的年级, 是否成功映射)
        """
        if not grade_str or grade_str.strip() == '':
            return '', False

        # 清理输入
        clean_grade = grade_str.strip().lower()
        original_clean = grade_str.strip()

        # 检查是否已经是标准格式
        standard_grades = {'小一', '小二', '小三', '小四', '小五', '小六',
                          '中一', '中二', '中三', '中四', '中五', '中六'}
        if original_clean in standard_grades:
            return original_clean, True

        # 尝试映射
        standardized = (self.grade_mapping.get(clean_grade) or
                       self.grade_mapping.get(original_clean))

        if standardized:
            return standardized, True

        # 无法映射，返回原值
        return original_clean, False

    def scan_and_normalize(self, dry_run: bool = True) -> dict:
        """
        扫描并标准化所有学生记录

        Args:
            dry_run: 是否为干运行模式

        Returns:
            dict: 处理结果统计
        """
        print(f"{'[干运行模式]' if dry_run else '[执行模式]'} 开始处理学生年级标准化...")

        # 获取所有学生记录
        students = Student.query.all()
        self.stats['total_records'] = len(students)

        print(f"发现 {len(students)} 条学生记录")

        for student in students:
            current_grade = student.grade_level or ''

            if not current_grade:
                continue

            # 标准化年级
            normalized_grade, was_mapped = self.normalize_grade(current_grade)

            if was_mapped and normalized_grade != current_grade:
                # 成功映射且有变更
                self.stats['mapped_records'] += 1
                self.changes_preview.append({
                    'student_id': student.id,
                    'student_name': student.name,
                    'original_grade': current_grade,
                    'normalized_grade': normalized_grade
                })

                # 执行模式下应用变更
                if not dry_run:
                    student.grade_level = normalized_grade

            elif was_mapped and normalized_grade == current_grade:
                # 已经是标准格式
                self.stats['already_standard'] += 1

            else:
                # 无法映射
                self.stats['unmapped_records'] += 1
                self.unmapped_details.append({
                    'student_id': student.id,
                    'student_name': student.name,
                    'original_grade': current_grade,
                    'cleaned_grade': current_grade.strip().lower()
                })

        # 执行模式下提交变更
        if not dry_run and self.stats['mapped_records'] > 0:
            try:
                db.session.commit()
                print(f"成功更新 {self.stats['mapped_records']} 条记录")
            except Exception as e:
                db.session.rollback()
                print(f"更新失败: {e}")
                return {'success': False, 'error': str(e)}

        return {'success': True, 'stats': self.stats}

    def generate_report(self) -> str:
        """生成处理报告"""
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        report_path = f"grade_normalization_report_{timestamp}.txt"

        with open(report_path, 'w', encoding='utf-8') as f:
            f.write("年级标准化处理报告\n")
            f.write("=" * 50 + "\n\n")
            f.write(f"处理时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")

            f.write("处理统计:\n")
            f.write(f"- 总记录数: {self.stats['total_records']}\n")
            f.write(f"- 成功映射: {self.stats['mapped_records']}\n")
            f.write(f"- 已是标准格式: {self.stats['already_standard']}\n")
            f.write(f"- 无法映射: {self.stats['unmapped_records']}\n\n")

            if self.changes_preview:
                f.write("变更预览 (前20条):\n")
                f.write("-" * 80 + "\n")
                f.write(f"{'学生ID':<8} {'学生姓名':<10} {'原年级':<10} {'新年级':<10}\n")
                f.write("-" * 80 + "\n")

                for change in self.changes_preview[:20]:
                    f.write(f"{change['student_id']:<8} {change['student_name']:<10} "
                           f"{change['original_grade']:<10} {change['normalized_grade']:<10}\n")

                if len(self.changes_preview) > 20:
                    f.write(f"... 还有 {len(self.changes_preview) - 20} 条记录\n")

                f.write("\n")

            if self.unmapped_details:
                f.write("无法映射的记录:\n")
                f.write("-" * 80 + "\n")
                f.write(f"{'学生ID':<8} {'学生姓名':<10} {'原年级':<15} {'清理后':<15}\n")
                f.write("-" * 80 + "\n")

                for detail in self.unmapped_details[:20]:
                    f.write(f"{detail['student_id']:<8} {detail['student_name']:<10} "
                           f"{detail['original_grade']:<15} {detail['cleaned_grade']:<15}\n")

                if len(self.unmapped_details) > 20:
                    f.write(f"... 还有 {len(self.unmapped_details) - 20} 条记录\n")

                f.write("\n")

                # 生成CSV详细报告
                csv_path = f"unmapped_grades_{timestamp}.csv"
                with open(csv_path, 'w', newline='', encoding='utf-8') as csvfile:
                    fieldnames = ['student_id', 'student_name', 'original_grade', 'cleaned_grade']
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(self.unmapped_details)

                f.write(f"详细报告已保存到: {csv_path}\n")

        print(f"\n报告已生成: {report_path}")
        return report_path

def main():
    """主函数"""
    if len(sys.argv) != 2 or sys.argv[1] not in ['--dry-run', '--execute']:
        print("使用方法:")
        print("  python scripts/normalize_grade_levels.py --dry-run    # 预览模式")
        print("  python scripts/normalize_grade_levels.py --execute   # 执行模式")
        sys.exit(1)

    dry_run = sys.argv[1] == '--dry-run'

    # 初始化应用上下文
    from src.app import create_app
    app = create_app()

    with app.app_context():
        # 创建标准化处理器
        normalizer = GradeNormalizer()

        # 执行处理
        result = normalizer.scan_and_normalize(dry_run=dry_run)

        if not result['success']:
            print(f"处理失败: {result.get('error', '未知错误')}")
            sys.exit(1)

        # 生成报告
        normalizer.generate_report()

        # 输出统计信息
        stats = result['stats']
        print("\n处理完成!")
        print(f"总记录数: {stats['total_records']}")
        print(f"成功映射: {stats['mapped_records']}")
        print(f"已是标准格式: {stats['already_standard']}")
        print(f"无法映射: {stats['unmapped_records']}")

        if dry_run and stats['mapped_records'] > 0:
            print(f"\n使用 --execute 参数执行实际更新")

if __name__ == '__main__':
    main()
