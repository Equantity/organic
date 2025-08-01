#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Schrödinger 环境检测和配置脚本
用于检查 Schrödinger 软件的安装状态和配置
"""

import os
import subprocess
import sys
from pathlib import Path

def check_environment_variables():
    """检查 Schrödinger 相关环境变量"""
    print("=== 检查环境变量 ===")
    
    schrodinger_home = os.environ.get('SCHRODINGER')
    if schrodinger_home:
        print(f"✓ SCHRODINGER: {schrodinger_home}")
        if os.path.exists(schrodinger_home):
            print(f"  目录存在: {schrodinger_home}")
        else:
            print(f"  ⚠️  目录不存在: {schrodinger_home}")
    else:
        print("✗ SCHRODINGER 环境变量未设置")
    
    license_file = os.environ.get('SCHRODINGER_LICENSE_FILE')
    if license_file:
        print(f"✓ SCHRODINGER_LICENSE_FILE: {license_file}")
        if license_file.startswith('@'):
            print("  使用网络许可证服务器")
        elif os.path.exists(license_file):
            print(f"  许可证文件存在: {license_file}")
        else:
            print(f"  ⚠️  许可证文件不存在: {license_file}")
    else:
        print("✗ SCHRODINGER_LICENSE_FILE 环境变量未设置")
    
    print()

def find_schrodinger_installations():
    """查找系统中的 Schrödinger 安装"""
    print("=== 搜索 Schrödinger 安装 ===")
    
    installations = []
    
    # Windows 路径
    if sys.platform == 'win32':
        base_paths = [
            Path("C:/Program Files"),
            Path("C:/Program Files (x86)")
        ]
        
        for base_path in base_paths:
            if base_path.exists():
                for item in base_path.iterdir():
                    if item.is_dir() and item.name.lower().startswith('schrodinger'):
                        glide_exe = item / "glide.exe"
                        if glide_exe.exists():
                            installations.append(str(item))
                            print(f"✓ 找到安装: {item}")
    
    # Linux 路径
    elif sys.platform.startswith('linux'):
        base_paths = [
            Path("/opt"),
            Path("/usr/local")
        ]
        
        for base_path in base_paths:
            if base_path.exists():
                for item in base_path.iterdir():
                    if item.is_dir() and item.name.lower().startswith('schrodinger'):
                        glide_bin = item / "glide"
                        if glide_bin.exists():
                            installations.append(str(item))
                            print(f"✓ 找到安装: {item}")
    
    # macOS 路径
    elif sys.platform == 'darwin':
        base_path = Path("/Applications")
        if base_path.exists():
            for item in base_path.iterdir():
                if item.is_dir() and item.name.lower().startswith('schrodinger'):
                    glide_bin = item / "glide"
                    if glide_bin.exists():
                        installations.append(str(item))
                        print(f"✓ 找到安装: {item}")
    
    if not installations:
        print("✗ 未找到 Schrödinger 安装")
    
    print()
    return installations

def test_glide_command():
    """测试 glide 命令是否可用"""
    print("=== 测试 Glide 命令 ===")
    
    commands_to_try = ['glide', 'glide.exe']
    
    for cmd in commands_to_try:
        try:
            result = subprocess.run(
                [cmd, '-h'], 
                capture_output=True, 
                text=True, 
                timeout=10
            )
            if result.returncode == 0:
                print(f"✓ {cmd} 命令可用")
                return True
            else:
                print(f"✗ {cmd} 命令执行失败")
                if result.stderr:
                    print(f"  错误信息: {result.stderr.strip()}")
        except subprocess.TimeoutExpired:
            print(f"✗ {cmd} 命令超时")
        except FileNotFoundError:
            print(f"✗ {cmd} 命令未找到")
        except Exception as e:
            print(f"✗ {cmd} 命令测试失败: {e}")
    
    print()
    return False

def test_license():
    """测试许可证状态"""
    print("=== 测试许可证状态 ===")
    
    try:
        result = subprocess.run(
            ['licadmin', 'STAT'], 
            capture_output=True, 
            text=True, 
            timeout=10
        )
        if result.returncode == 0:
            print("✓ 许可证状态正常")
            print(f"许可证信息:\n{result.stdout}")
            return True
        else:
            print("✗ 许可证检查失败")
            if result.stderr:
                print(f"错误信息: {result.stderr.strip()}")
    except subprocess.TimeoutExpired:
        print("✗ 许可证检查超时")
    except FileNotFoundError:
        print("✗ licadmin 命令未找到")
    except Exception as e:
        print(f"✗ 许可证检查失败: {e}")
    
    print()
    return False

def generate_setup_commands(installations):
    """生成环境变量设置命令"""
    if not installations:
        return
    
    print("=== 推荐的环境变量设置 ===")
    
    latest_installation = installations[0]  # 假设第一个是最新的
    
    if sys.platform == 'win32':
        print("Windows PowerShell 命令:")
        print(f'$env:SCHRODINGER="{latest_installation}"')
        print(f'$env:PATH="$env:PATH;{latest_installation}"')
        print()
        print("Windows 批处理命令:")
        print(f'set SCHRODINGER={latest_installation}')
        print(f'set PATH=%PATH%;{latest_installation}')
    else:
        print("Bash 命令 (添加到 ~/.bashrc 或 ~/.zshrc):")
        print(f'export SCHRODINGER="{latest_installation}"')
        print(f'export PATH="$SCHRODINGER:$PATH"')
    
    print()
    print("许可证配置 (根据实际情况选择一种):")
    print("# 网络许可证服务器")
    if sys.platform == 'win32':
        print('$env:SCHRODINGER_LICENSE_FILE="@license_server:27000"')
    else:
        print('export SCHRODINGER_LICENSE_FILE="@license_server:27000"')
    
    print("# 本地许可证文件")
    if sys.platform == 'win32':
        print('$env:SCHRODINGER_LICENSE_FILE="C:\\path\\to\\license.lic"')
    else:
        print('export SCHRODINGER_LICENSE_FILE="/path/to/license.lic"')
    
    print()

def main():
    """主函数"""
    print("Schrödinger 环境检测工具")
    print("=" * 50)
    
    # 检查环境变量
    check_environment_variables()
    
    # 查找安装
    installations = find_schrodinger_installations()
    
    # 测试命令
    glide_works = test_glide_command()
    
    # 测试许可证
    license_works = test_license()
    
    # 生成设置建议
    if installations and not glide_works:
        generate_setup_commands(installations)
    
    # 总结
    print("=== 检测总结 ===")
    if glide_works and license_works:
        print("✓ Schrödinger 环境配置完整，可以正常使用")
    elif glide_works:
        print("⚠️  Glide 可用，但许可证可能有问题")
    elif installations:
        print("⚠️  找到 Schrödinger 安装，但需要配置环境变量")
    else:
        print("✗ 未找到 Schrödinger 安装")
        print("请参考 SCHRODINGER_SETUP.md 文件进行安装和配置")

if __name__ == "__main__":
    main()