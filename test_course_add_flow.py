#!/usr/bin/env python3
"""
课程添加流程测试脚本
用于验证本地环境的课程添加功能是否正常工作
"""

import sys
import os
import requests
from urllib.parse import urljoin, urlparse
import time

# 添加项目路径
project_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(project_root, 'src'))

def test_course_add_flow(base_url="http://localhost:5001"):
    """测试课程添加完整流程"""
    
    print("="*60)
    print("课程添加流程测试")
    print("="*60)
    
    # 创建会话以保持登录状态
    session = requests.Session()
    
    # 1. 测试主页访问
    print("\n1. 测试主页访问...")
    try:
        response = session.get(urljoin(base_url, "/"))
        print(f"   状态码: {response.status_code}")
        if response.status_code == 200:
            print("   ✓ 主页访问成功")
        else:
            print(f"   ✗ 主页访问失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"   ✗ 主页访问异常: {e}")
        return False
    
    # 2. 测试主时间表页面
    print("\n2. 测试主时间表页面...")
    try:
        response = session.get(urljoin(base_url, "/master_timetable"))
        print(f"   状态码: {response.status_code}")
        if response.status_code == 200:
            print("   ✓ 主时间表页面访问成功")
            # 检查页面内容
            if "clickable-timeslot" in response.text:
                print("   ✓ 找到可点击时间段元素")
            else:
                print("   ⚠ 未找到可点击时间段元素")
        else:
            print(f"   ✗ 主时间表页面访问失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"   ✗ 主时间表页面访问异常: {e}")
        return False
    
    # 3. 测试添加课程页面（GET请求）
    print("\n3. 测试添加课程页面（空参数）...")
    try:
        response = session.get(urljoin(base_url, "/add_schedule"))
        print(f"   状态码: {response.status_code}")
        if response.status_code == 200:
            print("   ✓ 添加课程页面访问成功")
        else:
            print(f"   ✗ 添加课程页面访问失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"   ✗ 添加课程页面访问异常: {e}")
        return False
    
    # 4. 测试带预填参数的添加课程页面
    print("\n4. 测试带预填参数的添加课程页面...")
    prefill_params = {
        'date': '2025-01-15',
        'start_time': '10:00',
        'end_time': '11:00',
        'classroom_id': '1',
        'prefill': 'true'
    }
    try:
        response = session.get(urljoin(base_url, "/add_schedule"), params=prefill_params)
        print(f"   状态码: {response.status_code}")
        print(f"   URL: {response.url}")
        if response.status_code == 200:
            print("   ✓ 带预填参数的添加课程页面访问成功")
            # 检查预填数据是否正确显示
            if "2025-01-15" in response.text and "10:00" in response.text:
                print("   ✓ 预填数据正确显示")
            else:
                print("   ⚠ 预填数据可能未正确显示")
        else:
            print(f"   ✗ 带预填参数的添加课程页面访问失败: {response.status_code}")
            return False
    except Exception as e:
        print(f"   ✗ 带预填参数的添加课程页面访问异常: {e}")
        return False
    
    # 5. 测试API端点
    print("\n5. 测试相关API端点...")
    
    # 测试教师列表
    try:
        response = session.get(urljoin(base_url, "/api/teachers"))
        if response.status_code == 200:
            print("   ✓ 教师API正常")
        else:
            print(f"   ⚠ 教师API异常: {response.status_code}")
    except:
        print("   ⚠ 教师API不可访问")
    
    # 测试学生列表
    try:
        response = session.get(urljoin(base_url, "/api/students"))
        if response.status_code == 200:
            print("   ✓ 学生API正常")
        else:
            print("   ⚠ 学生API异常: {response.status_code}")
    except:
        print("   ⚠ 学生API不可访问")
    
    print("\n" + "="*60)
    print("测试完成")
    print("="*60)
    
    return True

def test_log_generation():
    """测试日志生成"""
    print("\n检查日志文件...")
    
    log_dir = os.path.join(os.path.dirname(__file__), 'logs')
    expected_logs = ['app_detailed.log', 'error_detailed.log']
    
    for log_file in expected_logs:
        log_path = os.path.join(log_dir, log_file)
        if os.path.exists(log_path):
            size = os.path.getsize(log_path)
            print(f"   ✓ {log_file} 存在 ({size} 字节)")
        else:
            print(f"   ✗ {log_file} 不存在")

if __name__ == "__main__":
    # 检查命令行参数
    if len(sys.argv) > 1:
        base_url = sys.argv[1]
    else:
        base_url = "http://localhost:5001"
    
    print(f"测试目标: {base_url}")
    
    # 运行测试
    success = test_course_add_flow(base_url)
    
    # 检查日志
    test_log_generation()
    
    if success:
        print("\n✓ 所有核心功能测试通过")
        print("\n建议步骤:")
        print("1. 在阿里云服务器上运行相同的测试")
        print("2. 对比本地和云端的日志输出")
        print("3. 检查浏览器控制台的JavaScript日志")
        exit(0)
    else:
        print("\n✗ 测试发现问题，请检查应用配置")
        exit(1)
