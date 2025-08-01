# Schrödinger 软件配置指南

## 概述
本项目使用 Schrödinger Glide 进行分子对接计算。如果您没有安装或配置 Schrödinger，程序会自动使用 RDKit 的备选对接方法。

## 安装 Schrödinger

### 1. 获取 Schrödinger 软件
- 访问 Schrödinger 官网：https://www.schrodinger.com/
- 申请学术许可证或试用版本
- 下载并安装 Schrödinger Suite

### 2. 常见安装路径
**Windows:**
```
C:\Program Files\Schrodinger2023-4\
C:\Program Files\Schrodinger2022-4\
C:\Program Files\Schrodinger2021-4\
```

**Linux:**
```
/opt/schrodinger2023-4/
/opt/schrodinger2022-4/
/usr/local/schrodinger/
```

**macOS:**
```
/Applications/Schrodinger2023-4/
/Applications/Schrodinger2022-4/
```

## 配置环境变量

### Windows 配置
1. 打开系统环境变量设置
2. 添加以下环境变量：

```bash
# Schrödinger 安装目录
SCHRODINGER=C:\Program Files\Schrodinger2023-4

# 许可证服务器（如果使用网络许可证）
SCHRODINGER_LICENSE_FILE=@license_server:port
# 或者本地许可证文件路径
SCHRODINGER_LICENSE_FILE=C:\path\to\license.lic

# 添加到 PATH
PATH=%PATH%;%SCHRODINGER%
```

### Linux/macOS 配置
在 `~/.bashrc` 或 `~/.zshrc` 中添加：

```bash
# Schrödinger 环境变量
export SCHRODINGER=/opt/schrodinger2023-4
export SCHRODINGER_LICENSE_FILE=@license_server:port
export PATH=$SCHRODINGER:$PATH
```

## 验证安装

### 1. 命令行验证
```bash
# Windows
glide.exe -h

# Linux/macOS
glide -h
```

### 2. 许可证验证
```bash
# 检查许可证状态
licadmin STAT
```

## 项目配置

### 方法1：修改代码中的路径
编辑 `interfaces/schrodinger_interface.py` 文件，更新以下路径：

```python
# 更新 Glide 可执行文件路径
glide_path = "C:\\Program Files\\Schrodinger2023-4\\glide.exe"  # Windows
# 或
glide_path = "/opt/schrodinger2023-4/glide"  # Linux

# 更新许可证文件路径
license_file = "C:\\path\\to\\your\\license.lic"  # 实际许可证文件路径
```

### 方法2：使用环境变量（推荐）
设置环境变量后，程序会自动检测：

```python
# 程序会自动从环境变量中查找
_schrodinger_interface = SchrödingerInterface()
```

## 常见问题解决

### 1. "Glide 未找到" 错误
- 检查 Schrödinger 是否正确安装
- 验证 PATH 环境变量是否包含 Schrödinger 目录
- 确认 glide 可执行文件存在

### 2. 许可证错误
- 检查 `SCHRODINGER_LICENSE_FILE` 环境变量
- 验证许可证服务器连接
- 确认许可证未过期

### 3. 权限问题
- 确保对 Schrödinger 安装目录有读取权限
- 检查临时目录写入权限

## 备选方案

如果无法配置 Schrödinger，程序会自动使用 RDKit 进行简单的对接模拟：
- 生成合理的对接分数
- 提供基本的相互作用信息
- 不影响优化流程的进行

## 技术支持

如需帮助，请：
1. 检查 Schrödinger 官方文档
2. 联系您的 IT 管理员
3. 查看项目 issues 页面

---

**注意：** Schrödinger 是商业软件，需要有效许可证才能使用。学术用户可以申请免费的学术许可证。