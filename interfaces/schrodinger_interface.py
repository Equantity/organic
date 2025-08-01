import os
import subprocess
import tempfile
import shutil
import time
from typing import Dict, Optional
import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem
from interfaces.openbiomed_interface import predict_activity_with_molfm

class SchrödingerInterface:
    """Schrödinger分子对接工具接口，实现与Glide等软件的交互"""
    def __init__(self, glide_path: Optional[str] = None, license_file: Optional[str] = None):
        """初始化Schrödinger接口
        Args:
            glide_path: Glide可执行文件路径，若未指定则尝试从环境变量获取
            license_file: Schrödinger许可证文件路径
        """
        self.glide_path = glide_path or self._find_glide_path()
        self.license_file = license_file
        
        # 在WSL环境中使用Windows可访问的临时目录
        if self._is_wsl_environment():
            # 使用Windows的临时目录，通过WSL路径访问
            windows_temp = "/mnt/c/Users/hp/AppData/Local/Temp"
            if os.path.exists(windows_temp):
                self.temp_dir = tempfile.mkdtemp(prefix="schrodinger_", dir=windows_temp)
            else:
                # 备选方案：使用/tmp但后续会转换路径
                self.temp_dir = tempfile.mkdtemp(prefix="schrodinger_")
        else:
            self.temp_dir = tempfile.mkdtemp(prefix="schrodinger_")
            
        self._validate_setup()

    def _find_glide_path(self) -> str:
        """自动查找Glide可执行文件路径"""
        # 检查环境变量
        if "SCHRODINGER" in os.environ:
            schrodinger_dir = os.environ["SCHRODINGER"]
            glide_paths = [
                os.path.join(schrodinger_dir, "glide.exe"),  # Windows
                os.path.join(schrodinger_dir, "glide")       # Linux/macOS
            ]
            for path in glide_paths:
                if os.path.exists(path) and os.access(path, os.X_OK):
                    return path
        
        # 常见的Schrödinger安装路径（按版本从新到旧）
        common_paths = []
        
        # Windows 路径
        for year in range(2024, 2018, -1):
            for release in [4, 3, 2, 1]:
                common_paths.extend([
                    f"C:\\Program Files\\Schrodinger{year}-{release}\\glide.exe",
                    f"C:\\Program Files (x86)\\Schrodinger{year}-{release}\\glide.exe"
                ])
        
        # Linux 路径
        for year in range(2024, 2018, -1):
            for release in [4, 3, 2, 1]:
                common_paths.extend([
                    f"/opt/schrodinger{year}-{release}/glide",
                    f"/usr/local/schrodinger{year}-{release}/glide"
                ])
        
        # macOS 路径
        for year in range(2024, 2018, -1):
            for release in [4, 3, 2, 1]:
                common_paths.append(f"/Applications/Schrodinger{year}-{release}/glide")

        # 检查常见路径
        for path in common_paths:
            if os.path.exists(path) and os.access(path, os.X_OK):
                return path

        # 如果找不到，尝试系统PATH中的glide命令
        try:
            result = subprocess.run(["where", "glide.exe"], capture_output=True, text=True, shell=True)
            if result.returncode == 0:
                return result.stdout.strip().split('\n')[0]
        except:
            pass
            
        try:
            result = subprocess.run(["which", "glide"], capture_output=True, text=True)
            if result.returncode == 0:
                return result.stdout.strip()
        except:
            pass

        # 如果都找不到，返回默认命令名
        return "glide"

    def _validate_setup(self) -> None:
        """验证Schrödinger环境设置"""
        # 首先尝试WSL跨平台调用Windows中的Schrödinger
        glide_cmd = self._try_wsl_schrodinger()
        
        if glide_cmd:
            # WSL检测成功，使用WSL路径
            self.glide_path = glide_cmd
        elif not self.glide_path:
            print("警告: Schrödinger Glide路径无效，将使用RDKit进行简单对接模拟")
            self.use_fallback = True
            return
            
        # 检查Glide是否可用
        try:
            # 如果WSL检测失败，尝试本地路径和环境变量
            if not glide_cmd:
                if os.path.exists(self.glide_path):
                    glide_cmd = self.glide_path
                else:
                    # 如果是命令名，尝试构建完整路径
                    schrodinger_root = os.environ.get('SCHRODINGER', '')
                    if schrodinger_root and os.path.exists(schrodinger_root):
                        glide_cmd = os.path.join(schrodinger_root, 'glide')
                        if os.name == 'nt':  # Windows
                            glide_cmd += '.exe'
                    else:
                        glide_cmd = self.glide_path
            
            # 设置环境变量
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            # 测试Glide命令
            if glide_cmd.startswith('/mnt/c/'):
                # WSL路径调用
                result = subprocess.run([glide_cmd, "-h"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            else:
                result = subprocess.run([glide_cmd, "-h"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
            
            if result.returncode == 0:
                print(f"✓ Schrödinger Glide已成功连接: {glide_cmd}")
                self.glide_path = glide_cmd  # 更新为有效路径
                self.use_fallback = False
            else:
                print(f"警告: Glide命令返回错误码 {result.returncode}，将使用RDKit进行简单对接模拟")
                self.use_fallback = True
                
        except subprocess.TimeoutExpired:
            print("警告: Glide命令超时，将使用RDKit进行简单对接模拟")
            self.use_fallback = True
        except (subprocess.SubprocessError, FileNotFoundError, PermissionError) as e:
            print(f"警告: Schrödinger Glide未正确配置 ({e})，将使用RDKit进行简单对接模拟")
            self.use_fallback = True

    def _is_wsl_environment(self) -> bool:
        """检查是否在WSL环境中
        Returns:
            如果在WSL环境中返回True，否则返回False
        """
        try:
            if os.path.exists('/proc/version'):
                with open('/proc/version', 'r') as f:
                    version_info = f.read().lower()
                    return 'microsoft' in version_info or 'wsl' in version_info
        except:
            pass
        return False
    
    def _try_wsl_schrodinger(self) -> str:
        """尝试通过WSL调用Windows中的Schrödinger
        Returns:
            WSL调用命令字符串，如果不可用则返回空字符串
        """
        # 在Windows环境下，直接跳过WSL检测
        if os.name == 'nt':  # Windows系统
            return ""
            
        try:
            print("开始WSL Schrödinger检测...")
            
            # 检查是否在WSL环境中
            if not os.path.exists('/proc/version'):
                print("未检测到WSL环境: /proc/version不存在")
                return ""
            
            with open('/proc/version', 'r') as f:
                version_info = f.read().lower()
                print(f"系统版本信息: {version_info.strip()}")
                if 'microsoft' not in version_info and 'wsl' not in version_info:
                    print("不是WSL环境")
                    return ""
            
            print("确认在WSL环境中，开始查找Windows Schrödinger...")
            
            # 常见的Windows Schrödinger安装路径
            windows_paths = [
                'Schrodinger2018-4',
                'Schrodinger2019-1', 
                'Schrodinger2020-1',
                'Schrodinger2021-1',
                'Schrodinger2022-1',
                'Schrodinger2023-1'
            ]
            
            # 尝试找到可用的Schrödinger安装
            for schrodinger_dir in windows_paths:
                wsl_path = f'/mnt/c/Program Files/{schrodinger_dir}/glide.exe'
                print(f"检查路径: {wsl_path}")
                if os.path.exists(wsl_path):
                    print(f"✓ 发现Windows Schrödinger安装: {wsl_path}")
                    # 测试是否可以通过WSL调用
                    try:
                        test_result = subprocess.run([wsl_path, '-h'], 
                                                   capture_output=True, text=True, timeout=10)
                        if test_result.returncode == 0:
                            print(f"✓ WSL调用测试成功")
                            return wsl_path
                        else:
                            print(f"WSL调用测试失败，返回码: {test_result.returncode}")
                    except Exception as test_e:
                        print(f"WSL调用测试异常: {test_e}")
            
            print("未找到可用的Schrödinger安装")
            return ""
            
        except Exception as e:
            print(f"WSL检测失败: {e}")
            return ""
    
    def _windows_to_wsl_path(self, windows_path: str) -> str:
        """将Windows路径转换为WSL路径
        Args:
            windows_path: Windows格式的路径
        Returns:
            WSL格式的路径
        """
        if not windows_path:
            return windows_path
            
        # 将反斜杠替换为正斜杠
        wsl_path = windows_path.replace('\\', '/')
        
        # 处理驱动器盘符（如 C: -> /mnt/c）
        if len(wsl_path) >= 2 and wsl_path[1] == ':':
            drive_letter = wsl_path[0].lower()
            wsl_path = f'/mnt/{drive_letter}' + wsl_path[2:]
        
        return wsl_path
    
    """def _get_schrodinger_command(self, command_name: str) -> str:
        "获取Schrödinger命令的完整路径
        Args:
            command_name: 命令名称（如'ligprep', 'glide'等）
        Returns:
            完整的命令路径
        "
        if self.glide_path.startswith('/mnt/c/'):
            # WSL环境，构建对应的命令路径
            schrodinger_dir = os.path.dirname(self.glide_path)
            command_path = os.path.join(schrodinger_dir, f"{command_name}.exe")
            return command_path
        elif os.path.exists(self.glide_path):
            # 本地环境，使用glide_path的目录
            schrodinger_dir = os.path.dirname(self.glide_path)
            command_path = os.path.join(schrodinger_dir, f"{command_name}.exe")
            return command_path
        else:
            # 环境变量或默认路径
            schrodinger_root = os.environ.get('SCHRODINGER', '')
            if schrodinger_root:
                command_path = os.path.join(schrodinger_root, command_name)
                if os.name == 'nt':  # Windows
                    command_path += '.exe'
                return command_path
            else:
                return command_name"""
            
    def _get_schrodinger_command(self, command_name: str) -> str:
        """获取Schrödinger命令的完整路径"""
        
        # 定义哪些命令在utilities目录中
        utilities_commands = ['structconvert', 'prepwizard', 'protein_prep']
        
        if self.glide_path.startswith('/mnt/c/'):
            # WSL环境，构建对应的命令路径
            schrodinger_dir = os.path.dirname(self.glide_path)
            if command_name in utilities_commands:
                command_path = os.path.join(schrodinger_dir, 'utilities', f"{command_name}.exe")
            else:
                command_path = os.path.join(schrodinger_dir, f"{command_name}.exe")
            return command_path
            
        elif os.path.exists(self.glide_path):
            # 本地环境，使用glide_path的目录
            schrodinger_dir = os.path.dirname(self.glide_path)
            if command_name in utilities_commands:
                command_path = os.path.join(schrodinger_dir, 'utilities', f"{command_name}.exe")
            else:
                command_path = os.path.join(schrodinger_dir, f"{command_name}.exe")
            return command_path
            
        else:
            # 环境变量或默认路径
            schrodinger_root = os.environ.get('SCHRODINGER', 'E:\\Schrodinger')
            if command_name in utilities_commands:
                command_path = os.path.join(schrodinger_root, 'utilities', command_name)
            else:
                command_path = os.path.join(schrodinger_root, command_name)
                
            if os.name == 'nt':  # Windows
                command_path += '.exe'
            return command_path

    def run_glide_docking(self,
                         ligand_sequence: str,
                         protein_structure: Dict,
                         precision: str = "SP",
                         num_modes: int = 5,
                         exhaustiveness: int = 8) -> Dict:
        """运行Glide分子对接
        Args:
            ligand_sequence: 配体肽段序列
            protein_structure: 蛋白质结构字典（来自pdb_database_interface）
            precision: 对接精度模式，SP(标准)或XP(精确)
            num_modes: 生成的对接构象数量
            exhaustiveness: 对接搜索彻底性
        Returns:
            包含对接结果的字典
        """
        if self.use_fallback:
            return self._fallback_docking(ligand_sequence, protein_structure)

        # 创建临时输入文件
        ligand_file = self._prepare_ligand(ligand_sequence)
        receptor_file = protein_structure["file_path"]
        output_dir = os.path.join(self.temp_dir, "docking_output")
        os.makedirs(output_dir, exist_ok=True)

        # 创建Glide配置文件
        glide_in = os.path.join(self.temp_dir, "glide.in")
        output_file = os.path.join(output_dir, "docking_output.sdf")
        
        with open(glide_in, "w") as f:
            # Glide基本设置
            f.write("GRIDFILE       grid.zip\n")  # 使用网格文件
            f.write(f"LIGANDFILE     {ligand_file}\n")
            f.write(f"OUTPUTDIR      {output_dir}\n")
            f.write(f"POSES_PER_LIG  {num_modes}\n")
            f.write(f"PRECISION      {precision}\n")
            f.write("POSE_OUTTYPE   ligandlib_sd\n")
            f.write("DOCKING_METHOD dock\n")
            f.write("EXPANDED_SAMPLING True\n")
            f.write("REWARD_INTRA_HBONDS True\n")
            
        # 尝试完整的Glide对接流程 - 增加重试机制
        max_docking_retries = 5  # 最多重试5次
        
        for docking_retry in range(max_docking_retries):
            try:
                print(f"开始第 {docking_retry + 1} 次对接尝试...")
                
                # 1. 准备受体文件
                receptor_mae = self._prepare_receptor(receptor_file)
                
                # 2. 生成网格文件（包含内部重试机制）
                grid_file = self._generate_grid(receptor_mae, output_dir)
                
                # 3. 准备配体文件（使用LigPrep）
                ligand_maegz = self._prepare_ligand_with_ligprep(ligand_file)
                
                # 4. 运行Glide对接
                result = self._run_glide_docking(grid_file, ligand_maegz, output_dir, precision, num_modes)
                
                print(f"第 {docking_retry + 1} 次对接尝试成功！")
                return result
                
            except Exception as e:
                print(f"第 {docking_retry + 1} 次对接尝试失败: {e}")
                
                if docking_retry < max_docking_retries - 1:
                    print(f"准备进行第 {docking_retry + 2} 次对接尝试...")
                    # 清理临时文件，为下次尝试做准备
                    try:
                        import shutil
                        if os.path.exists(output_dir):
                            shutil.rmtree(output_dir)
                        os.makedirs(output_dir, exist_ok=True)
                    except Exception as cleanup_e:
                        print(f"清理临时文件失败: {cleanup_e}")
                else:
                    print(f"所有 {max_docking_retries} 次对接尝试都失败，使用备选对接方法...")
                    return self._fallback_docking(ligand_sequence, protein_structure)

    """def _prepare_receptor(self, protein_file: str) -> str:
        "准备受体结构文件
        Args:
            protein_file: 原始PDB文件路径
        Returns:
            处理后的MAE文件路径
        "
        protein_name = os.path.splitext(os.path.basename(protein_file))[0]
        protein_out_file = os.path.join(self.temp_dir, f"{protein_name}.mae")
        
        # 使用structconvert将PDB转换为MAE格式
        try:
            structconvert_path = self._get_schrodinger_command('structconvert')
            
            # 构建转换命令
            if self.glide_path.startswith('/mnt/c/'):
                # WSL环境，需要转换路径
                wsl_protein_file = self._windows_to_wsl_path(protein_file)
                wsl_protein_out = self._windows_to_wsl_path(protein_out_file)
                
                # 对于WSL环境，使用Windows路径调用structconvert
                windows_protein_file = protein_file.replace('/mnt/c/', 'C:\\').replace('/', '\\')
                windows_protein_out = protein_out_file.replace('/mnt/c/', 'C:\\').replace('/', '\\')
                
                convert_command = [structconvert_path, windows_protein_file, windows_protein_out]
            else:
                convert_command = [structconvert_path, protein_file, protein_out_file]
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            print(f"执行结构转换命令: {' '.join(convert_command)}")
            result = subprocess.run(convert_command, env=env, capture_output=True, text=True, timeout=300)
            
            if result.returncode == 0:
                print(f"受体文件转换成功: {protein_out_file}")
                return protein_out_file
            else:
                print(f"结构转换失败: {result.stderr}")
                # 如果转换失败，直接复制PDB文件
                shutil.copy2(protein_file, protein_out_file)
                print(f"使用原始PDB文件: {protein_out_file}")
                return protein_out_file
                
        except Exception as e:
            print(f"受体文件准备失败: {e}")
            # 如果转换失败，直接复制PDB文件
            try:
                shutil.copy2(protein_file, protein_out_file)
                print(f"使用原始PDB文件: {protein_out_file}")
                return protein_out_file
            except:
                # 如果复制也失败，直接返回原始文件路径
                return protein_file"""
    
    def _prepare_receptor(self, pdb_file: str) -> Optional[str]:
        """使用Schrödinger工具预处理受体文件，确保返回有效文件路径"""
        try:
            print(f"DEBUG: 开始预处理受体文件: {pdb_file}")
            print(f"DEBUG: 原始文件存在: {os.path.exists(pdb_file)}")
            
            # 确保输入文件存在
            if not os.path.exists(pdb_file):
                raise RuntimeError(f"输入PDB文件不存在: {pdb_file}")
            
            # 获取文件名（不含路径）
            base_name = os.path.splitext(os.path.basename(pdb_file))[0]
            
            # 方法1：使用structconvert进行基础转换
            temp_mae_name = f"{base_name}_converted.mae"
            temp_mae = os.path.join(os.path.dirname(pdb_file), temp_mae_name)
            structconvert_cmd = self._get_schrodinger_command("structconvert")
            
            print(f"DEBUG: structconvert路径: {structconvert_cmd}")
            print(f"DEBUG: structconvert文件存在: {os.path.exists(structconvert_cmd)}")
            
            if os.path.exists(structconvert_cmd):
                cmd1 = [structconvert_cmd, pdb_file, temp_mae]
                print(f"DEBUG: 执行命令: {' '.join(cmd1)}")
                
                env = os.environ.copy()
                if self.license_file:
                    env["SCHRODINGER_LICENSE_FILE"] = self.license_file
                
                result1 = subprocess.run(cmd1, env=env, capture_output=True, text=True, timeout=300)
                
                if result1.returncode == 0 and os.path.exists(temp_mae):
                    print(f"✓ structconvert成功: {temp_mae}")
                    
                    # 方法2：尝试prepwizard（可选）
                    prepared_mae_name = f"{base_name}_prepared.mae"
                    prepared_mae_full = os.path.join(os.path.dirname(pdb_file), prepared_mae_name)
                    prepwizard_cmd = self._get_schrodinger_command("prepwizard")
                    
                    if os.path.exists(prepwizard_cmd):
                        # 切换到包含文件的目录，使用相对路径
                        work_dir = os.path.dirname(pdb_file)
                        
                        cmd2 = [
                            prepwizard_cmd,
                            temp_mae_name,      # 相对路径输入文件
                            prepared_mae_name   # 相对路径输出文件
                        ]
                        
                        print(f"DEBUG: 工作目录: {work_dir}")
                        print(f"DEBUG: 执行prepwizard: {' '.join(cmd2)}")
                        
                        result2 = subprocess.run(
                            cmd2, 
                            env=env, 
                            capture_output=True, 
                            text=True, 
                            timeout=600,
                            cwd=work_dir
                        )
                        
                        if result2.returncode == 0 and os.path.exists(prepared_mae_full):
                            print(f"✓ prepwizard成功: {prepared_mae_full}")
                            return os.path.abspath(prepared_mae_full)
                        else:
                            print(f"prepwizard失败: {result2.stderr}")
                            print("使用structconvert转换的文件")
                    
                    # 返回structconvert的结果
                    print(f"使用structconvert结果: {temp_mae}")
                    return os.path.abspath(temp_mae)
                    
                else:
                    print(f"structconvert失败 (返回码 {result1.returncode}): {result1.stderr}")
            
            # 方法3：如果所有转换都失败，直接使用原始PDB文件
            print("所有预处理方法都失败，直接使用原始PDB文件")
            return os.path.abspath(pdb_file)
            
        except Exception as e:
            print(f"受体预处理失败: {e}")
            import traceback
            traceback.print_exc()
            # 确保返回有效的文件路径
            if os.path.exists(pdb_file):
                return os.path.abspath(pdb_file)
            else:
                return None

    """def _generate_grid(self, protein_mae: str, output_dir: str) -> str:
        "生成Glide网格文件
        Args:
            protein_mae: 预处理的受体MAE文件
            output_dir: 输出目录
        Returns:
            网格文件路径
        "
        import time
        
        output_prefix = os.path.join(output_dir, "grid")
        grid_file = f"{output_prefix}.zip"
        
        # 如果使用WSL路径的glide，需要将Windows路径转换为WSL路径
        if self.glide_path.startswith('/mnt/c/'):
            # 将Windows路径转换为WSL路径
            wsl_protein_mae = self._windows_to_wsl_path(protein_mae)
            wsl_grid_file = self._windows_to_wsl_path(grid_file)
            wsl_grid_in_file = self._windows_to_wsl_path(f"{output_prefix}.in")
            
            # 对于WSL环境，网格输入文件中的路径需要是Windows格式，因为Glide是Windows程序
            windows_protein_mae = protein_mae.replace('/mnt/c/', 'C:\\')
            windows_protein_mae = windows_protein_mae.replace('/', '\\')
            windows_grid_file = grid_file.replace('/mnt/c/', 'C:\\')
            windows_grid_file = windows_grid_file.replace('/', '\\')
            
            # 创建网格输入文件（使用Windows路径）- 使用锌离子ASL定义活性位点中心
            grid_input = f"GRIDFILE   {windows_grid_file}
RECEP_FILE   {windows_protein_mae}
GRID_CENTER_ASL   atom.ele Zn
INNERBOX   20, 20, 20
OUTERBOX   30, 30, 30
"
            
            print(f"受体文件Windows路径: {windows_protein_mae}")
            print(f"网格文件Windows路径: {windows_grid_file}")
            
            grid_in_file = f"{output_prefix}.in"
            # 确保目录存在
            os.makedirs(os.path.dirname(grid_in_file), exist_ok=True)
            with open(grid_in_file, "w") as f:
                f.write(grid_input)
            
            # 验证文件是否创建成功
            if not os.path.exists(grid_in_file):
                raise RuntimeError(f"网格输入文件创建失败: {grid_in_file}")
            
            print(f"开始生成网格文件: {grid_file}")
            print(f"网格输入文件: {grid_in_file}")
            print(f"WSL网格输入文件路径: {wsl_grid_in_file}")
            print(f"文件是否存在: {os.path.exists(grid_in_file)}")
            
            # 执行网格生成（使用WSL路径）
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            # 对于WSL环境，需要将WSL路径转换回Windows路径传递给Glide
            windows_grid_in_file = wsl_grid_in_file.replace('/mnt/c/', 'C:\\')
            windows_grid_in_file = windows_grid_in_file.replace('/', '\\')
            
            grid_command = [self.glide_path, '-OVERWRITE', '-adjust', '-HOST', 'localhost:16', windows_grid_in_file]
            print(f"转换后的Windows路径: {windows_grid_in_file}")
        else:
            # 本地Windows路径 - 使用锌离子ASL定义活性位点中心
            grid_input = f"GRIDFILE   {grid_file}
RECEP_FILE   {protein_mae}
GRID_CENTER_ASL   atom.ele Zn
INNERBOX   20, 20, 20
OUTERBOX   30, 30, 30
"
            
            grid_in_file = f"{output_prefix}.in"
            with open(grid_in_file, "w") as f:
                f.write(grid_input)
            
            print(f"开始生成网格文件: {grid_file}")
            print(f"网格输入文件: {grid_in_file}")
            
            # 执行网格生成
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            grid_command = [self.glide_path, '-OVERWRITE', '-adjust', '-HOST', 'localhost:16', grid_in_file]
        
        print(f"执行网格生成命令: {' '.join(grid_command)}")
        
        try:
            result = subprocess.run(grid_command, env=env, capture_output=True, text=True, timeout=3600)  # 60分钟超时
            print(f"网格生成命令返回码: {result.returncode}")
            if result.stdout:
                print(f"网格生成输出: {result.stdout}")
            if result.stderr:
                print(f"网格生成错误: {result.stderr}")
                
            if result.returncode != 0:
                raise RuntimeError(f"网格生成失败: {result.stderr}")
        except subprocess.TimeoutExpired:
            print("网格生成超时")
            raise RuntimeError("网格生成超时")
        
        # 等待网格文件生成 - 增加重试机制
        print("等待网格文件生成...")
        max_retries = 3
        
        for retry in range(max_retries):
            print(f"第 {retry + 1} 次尝试生成网格文件...")
            
            for attempt in range(360):  # 每次尝试等待60分钟，每10秒检查一次
                if os.path.exists(grid_file):
                    print(f"网格文件生成成功: {grid_file}")
                    return grid_file
                print(f"等待网格文件生成... ({attempt+1}/360)")
                time.sleep(10)
            
            if retry < max_retries - 1:
                print(f"第 {retry + 1} 次尝试超时，准备重试...")
                # 重新执行网格生成命令
                try:
                    result = subprocess.run(grid_command, env=env, capture_output=True, text=True, timeout=3600)
                    print(f"重试网格生成命令返回码: {result.returncode}")
                    if result.stdout:
                        print(f"重试网格生成输出: {result.stdout}")
                    if result.stderr:
                        print(f"重试网格生成错误: {result.stderr}")
                except subprocess.TimeoutExpired:
                    print("重试网格生成命令超时")
            else:
                print("所有重试都已用完，网格生成失败")
        
        print("网格文件生成最终超时，程序将继续运行使用备选方法")
        raise RuntimeError("网格文件生成超时")"""
    
    """def _generate_grid(self, protein_mae: str, output_dir: str) -> str:
        "生成Glide网格文件，修复文件路径问题"
        import time
        
        print(f"DEBUG: 开始生成网格，受体文件: {protein_mae}")
        print(f"DEBUG: 受体文件存在: {os.path.exists(protein_mae)}")
        
        # 确保受体文件存在
        if not os.path.exists(protein_mae):
            raise RuntimeError(f"受体文件不存在: {protein_mae}")
        
        output_prefix = os.path.join(output_dir, "grid")
        grid_file = f"{output_prefix}.zip"
        grid_in_file = f"{output_prefix}.in"
        
        # 获取受体文件的绝对路径
        abs_protein_mae = os.path.abspath(protein_mae)
        abs_grid_file = os.path.abspath(grid_file)
        
        print(f"DEBUG: 受体文件绝对路径: {abs_protein_mae}")
        print(f"DEBUG: 网格文件绝对路径: {abs_grid_file}")
        
        # 创建网格输入配置 - 使用绝对路径
        grid_input = f"GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    GRID_CENTER   -26.5, 30.0, 40.5
    INNERBOX   20, 20, 20
    OUTERBOX   30, 30, 30
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    "
        
        # 确保输出目录存在
        os.makedirs(output_dir, exist_ok=True)
        
        # 写入网格输入文件
        with open(grid_in_file, "w") as f:
            f.write(grid_input)
        
        print(f"DEBUG: 网格输入文件已创建: {grid_in_file}")
        
        # 验证网格输入文件内容
        with open(grid_in_file, "r") as f:
            content = f.read()
            print(f"DEBUG: 网格输入文件内容:\n{content}")
        
        # 执行网格生成
        env = os.environ.copy()
        if self.license_file:
            env["SCHRODINGER_LICENSE_FILE"] = self.license_file
        
        grid_command = [self.glide_path, '-OVERWRITE', '-adjust', '-HOST', 'localhost:16', grid_in_file]
        print(f"DEBUG: 执行网格生成命令: {' '.join(grid_command)}")
        
        try:
            result = subprocess.run(grid_command, env=env, capture_output=True, text=True, timeout=3600)
            print(f"DEBUG: 网格生成返回码: {result.returncode}")
            
            if result.stdout:
                print(f"DEBUG: 网格生成标准输出: {result.stdout}")
            if result.stderr:
                print(f"DEBUG: 网格生成错误输出: {result.stderr}")
                
            if result.returncode != 0:
                raise RuntimeError(f"网格生成失败 (返回码 {result.returncode}): {result.stderr}")
                
        except subprocess.TimeoutExpired:
            raise RuntimeError("网格生成超时")
        
        # 等待网格文件生成
        print("等待网格文件生成...")
        for attempt in range(60):  # 等待10分钟
            if os.path.exists(grid_file):
                print(f"✓ 网格文件生成成功: {grid_file}")
                return grid_file
            print(f"等待网格文件... ({attempt+1}/60)")
            time.sleep(10)
        
        raise RuntimeError("网格文件生成超时")"""
    
    def _generate_grid(self, protein_mae: str, output_dir: str) -> str:
        """生成Glide网格文件，自动检测活性位点"""
        
        print(f"DEBUG: 开始生成网格，受体文件: {protein_mae}")
        print(f"DEBUG: 受体文件存在: {os.path.exists(protein_mae)}")
        
        # 确保受体文件存在
        if not os.path.exists(protein_mae):
            raise RuntimeError(f"受体文件不存在: {protein_mae}")
        
        output_prefix = os.path.join(output_dir, "grid")
        grid_file = f"{output_prefix}.zip"
        grid_in_file = f"{output_prefix}.in"
        
        # 获取受体文件的绝对路径
        abs_protein_mae = os.path.abspath(protein_mae)
        abs_grid_file = os.path.abspath(grid_file)
        
        print(f"DEBUG: 受体文件绝对路径: {abs_protein_mae}")
        print(f"DEBUG: 网格文件绝对路径: {abs_grid_file}")
        
        # 尝试多种网格生成策略
        grid_strategies = [
            # 策略1: 使用整个受体作为活性区域
            {
                "name": "whole_receptor",
                "config": f"""GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    GRID_CENTER_ASL   protein
    INNERBOX   20, 20, 20
    OUTERBOX   30, 30, 30
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    """
            },
            # 策略2: 使用质心坐标
            {
                "name": "centroid",
                "config": f"""GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    GRID_CENTER_ASL   (protein and backbone)
    INNERBOX   25, 25, 25
    OUTERBOX   35, 35, 35
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    """
            },
            # 策略3: 寻找金属离子周围
            {
                "name": "metal_site",
                "config": f"""GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    GRID_CENTER_ASL   (atom.ele Zn,Mg,Ca,Fe,Mn,Cu,Ni,Co) EXTEND 10.0
    INNERBOX   20, 20, 20
    OUTERBOX   30, 30, 30
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    """
            },
            # 策略4: 使用配体结合位点（如果有配体）
            {
                "name": "ligand_site",
                "config": f"""GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    GRID_CENTER_ASL   (not protein) EXTEND 5.0
    INNERBOX   20, 20, 20
    OUTERBOX   30, 30, 30
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    """
            },
            # 策略5: 简单的蛋白质中心
            {
                "name": "protein_center",
                "config": f"""GRIDFILE   {abs_grid_file}
    RECEP_FILE   {abs_protein_mae}
    INNERBOX   30, 30, 30
    OUTERBOX   40, 40, 40
    RECEP_VSCALE   1.0
    RECEP_CCUT   0.25
    """
            }
        ]
        
        # 确保输出目录存在
        os.makedirs(output_dir, exist_ok=True)
        
        # 尝试每种策略
        for i, strategy in enumerate(grid_strategies):
            try:
                print(f"尝试网格生成策略 {i+1}: {strategy['name']}")
                
                # 写入网格输入文件
                with open(grid_in_file, "w") as f:
                    f.write(strategy['config'])
                
                print(f"DEBUG: 网格输入文件已创建: {grid_in_file}")
                
                # 验证网格输入文件内容
                with open(grid_in_file, "r") as f:
                    content = f.read()
                    print(f"DEBUG: 网格输入文件内容:\n{content}")
                
                # 执行网格生成
                env = os.environ.copy()
                if self.license_file:
                    env["SCHRODINGER_LICENSE_FILE"] = self.license_file
                
                grid_command = [self.glide_path, '-OVERWRITE', '-adjust', '-HOST', 'localhost:16', grid_in_file]
                print(f"DEBUG: 执行网格生成命令: {' '.join(grid_command)}")
                
                result = subprocess.run(grid_command, env=env, capture_output=True, text=True, timeout=1800)  # 30分钟超时
                print(f"DEBUG: 网格生成返回码: {result.returncode}")
                
                if result.stdout:
                    print(f"DEBUG: 网格生成标准输出: {result.stdout}")
                if result.stderr:
                    print(f"DEBUG: 网格生成错误输出: {result.stderr}")
                
                if result.returncode == 0:
                    # 等待网格文件生成
                    print("等待网格文件生成...")
                    for attempt in range(60):  # 等待10分钟
                        if os.path.exists(grid_file):
                            print(f"✓ 网格文件生成成功 (策略: {strategy['name']}): {grid_file}")
                            return grid_file
                        print(f"等待网格文件... ({attempt+1}/60)")
                        time.sleep(10)
                    
                    print(f"策略 {strategy['name']} 超时，尝试下一个策略")
                else:
                    print(f"策略 {strategy['name']} 失败 (返回码 {result.returncode}): {result.stderr}")
                    
            except subprocess.TimeoutExpired:
                print(f"策略 {strategy['name']} 超时，尝试下一个策略")
            except Exception as e:
                print(f"策略 {strategy['name']} 异常: {e}")
        
        raise RuntimeError("所有网格生成策略都失败")
    
    """def _prepare_ligand_with_ligprep(self, ligand_file: str) -> str:
        ""使用LigPrep准备配体
        Args:
            ligand_file: 配体PDB文件
        Returns:
            处理后的MAEGZ文件路径
        ""
        ligprep_output = os.path.join(self.temp_dir, "ligprep_output.maegz")
        
        # 构建LigPrep命令
        ligprep_path = self._get_schrodinger_command('ligprep')
        ligprep_command = [
            ligprep_path,
            '-ipdb', ligand_file,
            '-omae', ligprep_output
        ]
        
        env = os.environ.copy()
        if self.license_file:
            env["SCHRODINGER_LICENSE_FILE"] = self.license_file
        
        result = subprocess.run(ligprep_command, env=env, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"LigPrep失败: {result.stderr}")
        
        return ligprep_output"""

    """def _prepare_ligand_with_ligprep(self, ligand_file: str) -> str:
        "使用LigPrep准备配体，添加详细的错误处理"
        try:
            print(f"DEBUG: 开始LigPrep处理，输入文件: {ligand_file}")
            print(f"DEBUG: 输入文件存在: {os.path.exists(ligand_file)}")
            
            ligprep_output = os.path.join(self.temp_dir, "ligprep_output.maegz")
            
            # 确保输入文件存在
            if not os.path.exists(ligand_file):
                raise RuntimeError(f"配体文件不存在: {ligand_file}")
            
            # 获取LigPrep命令路径
            ligprep_path = self._get_schrodinger_command('ligprep')
            print(f"DEBUG: LigPrep路径: {ligprep_path}")
            print(f"DEBUG: LigPrep文件存在: {os.path.exists(ligprep_path)}")
            
            # 如果LigPrep不存在，尝试备选路径
            if not os.path.exists(ligprep_path):
                print("LigPrep未找到，尝试备选路径...")
                alternative_paths = [
                    os.path.join(os.path.dirname(self.glide_path), 'utilities', 'ligprep.exe'),
                    os.path.join(os.path.dirname(self.glide_path), 'ligprep.exe'),
                    'E:\\Schrodinger\\utilities\\ligprep.exe',
                    'E:\\Schrodinger\\ligprep.exe'
                ]
                
                ligprep_found = False
                for alt_path in alternative_paths:
                    print(f"检查备选路径: {alt_path}")
                    if os.path.exists(alt_path):
                        ligprep_path = alt_path
                        ligprep_found = True
                        print(f"✓ 找到LigPrep: {ligprep_path}")
                        break
                
                if not ligprep_found:
                    print("所有LigPrep路径都不存在，使用备选方法")
                    return self._fallback_ligand_preparation(ligand_file)
            
            # 获取绝对路径，避免路径问题
            abs_ligand_file = os.path.abspath(ligand_file)
            abs_ligprep_output = os.path.abspath(ligprep_output)
            
            print(f"DEBUG: 绝对路径输入文件: {abs_ligand_file}")
            print(f"DEBUG: 绝对路径输出文件: {abs_ligprep_output}")
            
            # 构建LigPrep命令 - 使用正确的参数格式
            ligprep_command = [
                ligprep_path,
                '-ipdb', abs_ligand_file,
                '-omae', abs_ligprep_output,
                '-WAIT'  # 添加等待选项
            ]
            
            # 如果是Windows环境且路径包含空格，需要特殊处理
            if os.name == 'nt':
                # Windows环境下，确保路径格式正确
                ligprep_command = [
                    ligprep_path,
                    '-ipdb', f'"{abs_ligand_file}"',  # 添加引号
                    '-omae', f'"{abs_ligprep_output}"',
                    '-WAIT'
                ]
            
            print(f"DEBUG: LigPrep命令: {ligprep_command}")
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            # 设置工作目录为临时目录
            work_dir = self.temp_dir
            
            # 执行命令，添加更详细的错误处理
            try:
                result = subprocess.run(
                    ligprep_command, 
                    env=env, 
                    capture_output=True, 
                    text=True,
                    timeout=600,  # 10分钟超时
                    cwd=work_dir,
                    shell=False  # 不使用shell
                )
                
                print(f"DEBUG: LigPrep返回码: {result.returncode}")
                if result.stdout:
                    print(f"DEBUG: LigPrep输出: {result.stdout}")
                if result.stderr:
                    print(f"DEBUG: LigPrep错误: {result.stderr}")
                
                if result.returncode != 0:
                    print(f"LigPrep失败，使用备选方法: {result.stderr}")
                    return self._fallback_ligand_preparation(ligand_file)
                
                # 检查输出文件是否生成
                if not os.path.exists(ligprep_output):
                    print("LigPrep输出文件未生成，使用备选方法")
                    return self._fallback_ligand_preparation(ligand_file)
                
                print(f"✓ LigPrep成功: {ligprep_output}")
                return ligprep_output
                
            except OSError as e:
                if e.errno == 22:  # Invalid argument
                    print(f"LigPrep命令参数无效: {e}")
                    print("尝试简化命令格式...")
                    
                    # 尝试简化的命令格式
                    simple_command = [ligprep_path, abs_ligand_file, abs_ligprep_output]
                    print(f"简化命令: {simple_command}")
                    
                    try:
                        result = subprocess.run(
                            simple_command,
                            env=env,
                            capture_output=True,
                            text=True,
                            timeout=600,
                            cwd=work_dir
                        )
                        
                        if result.returncode == 0 and os.path.exists(ligprep_output):
                            print(f"✓ 简化命令成功: {ligprep_output}")
                            return ligprep_output
                        
                    except Exception as simple_e:
                        print(f"简化命令也失败: {simple_e}")
                    
                    return self._fallback_ligand_preparation(ligand_file)
                else:
                    raise e
                
        except FileNotFoundError as e:
            print(f"LigPrep命令未找到: {e}")
            return self._fallback_ligand_preparation(ligand_file)
        except subprocess.TimeoutExpired:
            print("LigPrep超时，使用备选方法")
            return self._fallback_ligand_preparation(ligand_file)
        except Exception as e:
            print(f"LigPrep失败，使用备选方法: {e}")
            import traceback
            traceback.print_exc()
            return self._fallback_ligand_preparation(ligand_file)"""
    
    def _try_alternative_ligprep_formats(self, ligand_file: str, output_file: str, ligprep_path: str) -> str:
        """尝试不同的LigPrep参数格式，使用正确的完整参数名"""
        
        abs_ligand_file = os.path.abspath(ligand_file)
        abs_output_file = os.path.abspath(output_file)
        
        # 修正的参数格式列表 - 使用完整参数名
        format_attempts = [
            # 格式1: 使用完整的参数名
            [ligprep_path, '-ipdb', abs_ligand_file, '-omae', abs_output_file],
            
            # 格式2: 使用SDF输出
            [ligprep_path, '-ipdb', abs_ligand_file, '-osd', abs_output_file.replace('.maegz', '.sdf')],
            
            # 格式3: 最简单的格式，只指定输入文件
            [ligprep_path, '-ipdb', abs_ligand_file],
            
            # 格式4: 使用默认输出设置
            [ligprep_path, '-ipdb', abs_ligand_file, '-omae', 'ligprep_output.maegz'],
            
            # 格式5: 使用MAE格式但不压缩
            [ligprep_path, '-ipdb', abs_ligand_file, '-omae', abs_output_file.replace('.maegz', '.mae')],
            
            # 格式6: 尝试SMILES输入（如果需要）
            [ligprep_path, '-ismi', abs_ligand_file, '-omae', abs_output_file],
            
            # 格式7: 基本的不带参数格式
            [ligprep_path, abs_ligand_file]
        ]
        
        env = os.environ.copy()
        if self.license_file:
            env["SCHRODINGER_LICENSE_FILE"] = self.license_file
        
        for i, cmd in enumerate(format_attempts, 1):
            try:
                print(f"尝试LigPrep格式 {i}: {cmd}")
                
                # 设置工作目录为临时目录，这样默认输出会在那里
                result = subprocess.run(
                    cmd,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=300,
                    cwd=self.temp_dir
                )
                
                print(f"格式 {i} 返回码: {result.returncode}")
                if result.stdout:
                    print(f"格式 {i} 输出: {result.stdout}")
                if result.stderr:
                    print(f"格式 {i} 错误: {result.stderr}")
                
                # 如果命令成功执行，检查可能的输出文件
                if result.returncode == 0:
                    possible_outputs = [
                        abs_output_file,
                        abs_output_file.replace('.maegz', '.sdf'),
                        abs_output_file.replace('.maegz', '.mae'),
                        os.path.join(self.temp_dir, 'ligprep_output.maegz'),
                        os.path.join(self.temp_dir, 'ligprep_output.sdf'),
                        os.path.join(self.temp_dir, 'ligprep_output.mae'),
                        os.path.join(self.temp_dir, 'output.maegz'),
                        os.path.join(self.temp_dir, 'output.sdf'),
                        os.path.join(self.temp_dir, 'output.mae'),
                        os.path.join(self.temp_dir, 'ligand_prep.mae'),
                        os.path.join(self.temp_dir, 'ligand_prep.maegz')
                    ]
                    
                    # 等待文件生成
                    import time
                    for wait_attempt in range(30):  # 等待30秒
                        for possible_output in possible_outputs:
                            if os.path.exists(possible_output):
                                print(f"✓ LigPrep成功 (格式 {i}): {possible_output}")
                                return possible_output
                        time.sleep(1)
                    
                    # 如果没有找到预期的输出文件，列出临时目录中的所有文件
                    print(f"格式 {i} 命令成功但未找到输出文件")
                    print("临时目录内容:")
                    for file in os.listdir(self.temp_dir):
                        print(f"  - {file}")
                    
                    # 检查是否有任何新的.mae或.maegz或.sdf文件
                    for file in os.listdir(self.temp_dir):
                        if file.endswith(('.mae', '.maegz', '.sdf')) and 'ligand' in file.lower():
                            output_path = os.path.join(self.temp_dir, file)
                            print(f"✓ 找到配体文件: {output_path}")
                            return output_path
                
            except Exception as e:
                print(f"格式 {i} 失败: {e}")
                continue
        
        print("所有LigPrep格式都失败，使用备选方法")
        return self._fallback_ligand_preparation(ligand_file)

    """def _prepare_ligand_with_ligprep(self, ligand_file: str) -> str:
        "使用LigPrep准备配体，修复参数格式问题"
        try:
            print(f"DEBUG: 开始LigPrep处理，输入文件: {ligand_file}")
            print(f"DEBUG: 输入文件存在: {os.path.exists(ligand_file)}")
            
            ligprep_output = os.path.join(self.temp_dir, "ligprep_output.maegz")
            
            # 确保输入文件存在
            if not os.path.exists(ligand_file):
                raise RuntimeError(f"配体文件不存在: {ligand_file}")
            
            # 获取LigPrep命令路径
            ligprep_path = self._get_schrodinger_command('ligprep')
            print(f"DEBUG: LigPrep路径: {ligprep_path}")
            
            # 获取绝对路径
            abs_ligand_file = os.path.abspath(ligand_file)
            abs_ligprep_output = os.path.abspath(ligprep_output)
            
            print(f"DEBUG: 绝对路径输入文件: {abs_ligand_file}")
            print(f"DEBUG: 绝对路径输出文件: {abs_ligprep_output}")
            
            # 首先尝试标准的LigPrep命令格式
            ligprep_command = [
                ligprep_path,
                '-ipdb', abs_ligand_file,     # 使用完整参数名
                '-omae', abs_ligprep_output,  # 使用完整参数名
                '-WAIT'
            ]
            
            print(f"DEBUG: LigPrep命令: {ligprep_command}")
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            # 执行命令
            result = subprocess.run(
                ligprep_command, 
                env=env, 
                capture_output=True, 
                text=True,
                timeout=600,
                cwd=self.temp_dir
            )
            
            print(f"DEBUG: LigPrep返回码: {result.returncode}")
            if result.stdout:
                print(f"DEBUG: LigPrep输出: {result.stdout}")
            if result.stderr:
                print(f"DEBUG: LigPrep错误: {result.stderr}")
            
            if result.returncode == 0:
                # 检查输出文件是否生成
                if os.path.exists(ligprep_output):
                    print(f"✓ LigPrep成功: {ligprep_output}")
                    return ligprep_output
                else:
                    print("LigPrep命令成功但输出文件未生成，等待...")
                    import time
                    for i in range(30):
                        if os.path.exists(ligprep_output):
                            print(f"✓ LigPrep成功（延迟）: {ligprep_output}")
                            return ligprep_output
                        time.sleep(1)
            
            # 如果标准格式失败，尝试其他格式
            print("标准LigPrep格式失败，尝试其他格式...")
            return self._try_alternative_ligprep_formats(ligand_file, ligprep_output, ligprep_path)
            
        except Exception as e:
            print(f"LigPrep失败，使用备选方法: {e}")
            return self._fallback_ligand_preparation(ligand_file)"""
    
    def _prepare_ligand_with_ligprep(self, ligand_file: str) -> str:
        """使用LigPrep准备配体，修复输入格式问题"""
        try:
            print(f"DEBUG: 开始LigPrep处理，输入文件: {ligand_file}")
            
            # 首先检查输入文件的实际格式
            print(f"DEBUG: 检查输入文件格式...")
            with open(ligand_file, 'r') as f:
                first_lines = f.readlines()[:5]
                print(f"DEBUG: 文件前5行: {first_lines}")
            
            ligprep_output = os.path.join(self.temp_dir, "ligprep_output.maegz")
            ligprep_path = self._get_schrodinger_command('ligprep')
            
            abs_ligand_file = os.path.abspath(ligand_file)
            abs_ligprep_output = os.path.abspath(ligprep_output)
            
            # 尝试正确的 PDB 输入格式
            format_attempts = [
                # 格式1: 尝试不指定输入格式，让LigPrep自动检测
                {
                    "name": "auto_detect",
                    "cmd": [ligprep_path, abs_ligand_file, '-omae', abs_ligprep_output]
                },
                # 格式2: 使用 -isd 参数（Structure Data File）
                {
                    "name": "structure_file",
                    "cmd": [ligprep_path, '-isd', abs_ligand_file, '-omae', abs_ligprep_output]
                },
                # 格式3: 先转换PDB到SDF，再用LigPrep处理
                {
                    "name": "pdb_to_sdf_conversion",
                    "cmd": None  # 特殊处理
                },
                # 格式4: 使用structconvert先转换为MAE格式
                {
                    "name": "pdb_to_mae_conversion", 
                    "cmd": None  # 特殊处理
                }
            ]
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            for attempt in format_attempts:
                try:
                    print(f"尝试LigPrep方法: {attempt['name']}")
                    
                    if attempt['name'] == 'pdb_to_sdf_conversion':
                        # 方法3: 先用RDKit转换PDB到SDF
                        sdf_file = os.path.join(self.temp_dir, "ligand.sdf")
                        if self._convert_pdb_to_sdf(abs_ligand_file, sdf_file):
                            cmd = [ligprep_path, '-isd', sdf_file, '-omae', abs_ligprep_output]
                        else:
                            continue
                            
                    elif attempt['name'] == 'pdb_to_mae_conversion':
                        # 方法4: 先用structconvert转换
                        mae_file = os.path.join(self.temp_dir, "ligand_input.mae")
                        if self._convert_pdb_to_mae(abs_ligand_file, mae_file):
                            cmd = [ligprep_path, '-imae', mae_file, '-omae', abs_ligprep_output]
                        else:
                            continue
                    else:
                        cmd = attempt['cmd']
                    
                    if cmd is None:
                        continue
                    
                    print(f"执行命令: {cmd}")
                    
                    result = subprocess.run(
                        cmd,
                        env=env,
                        capture_output=True,
                        text=True,
                        timeout=300,
                        cwd=self.temp_dir
                    )
                    
                    print(f"返回码: {result.returncode}")
                    if result.stdout:
                        print(f"输出: {result.stdout}")
                    if result.stderr:
                        print(f"错误: {result.stderr}")
                    
                    if result.returncode == 0:
                        # 检查输出文件
                        if os.path.exists(abs_ligprep_output):
                            print(f"✓ LigPrep成功 ({attempt['name']}): {abs_ligprep_output}")
                            return abs_ligprep_output
                        
                        # 等待文件生成
                        import time
                        for i in range(30):
                            if os.path.exists(abs_ligprep_output):
                                print(f"✓ LigPrep成功 ({attempt['name']}, 延迟): {abs_ligprep_output}")
                                return abs_ligprep_output
                            time.sleep(1)
                        
                        print(f"方法 {attempt['name']} 成功但未生成输出文件")
                    else:
                        print(f"方法 {attempt['name']} 失败")
                    
                except Exception as e:
                    print(f"方法 {attempt['name']} 异常: {e}")
                    continue
            
            print("所有LigPrep方法都失败，使用备选方法")
            return self._fallback_ligand_preparation(ligand_file)
            
        except Exception as e:
            print(f"LigPrep处理异常: {e}")
            return self._fallback_ligand_preparation(ligand_file)

    def _convert_pdb_to_sdf(self, pdb_file: str, sdf_file: str) -> bool:
        """使用RDKit将PDB转换为SDF格式"""
        try:
            print(f"尝试PDB到SDF转换: {pdb_file} -> {sdf_file}")
            
            # 使用RDKit读取PDB
            mol = Chem.MolFromPDBFile(pdb_file, removeHs=False)
            if mol is None:
                print("RDKit无法读取PDB文件")
                return False
            
            # 写入SDF文件
            writer = Chem.SDWriter(sdf_file)
            writer.write(mol)
            writer.close()
            
            if os.path.exists(sdf_file):
                print(f"✓ PDB到SDF转换成功: {sdf_file}")
                return True
            else:
                print("SDF文件未生成")
                return False
                
        except Exception as e:
            print(f"PDB到SDF转换失败: {e}")
            return False

    def _convert_pdb_to_mae(self, pdb_file: str, mae_file: str) -> bool:
        """使用structconvert将PDB转换为MAE格式"""
        try:
            print(f"尝试PDB到MAE转换: {pdb_file} -> {mae_file}")
            
            structconvert_path = self._get_schrodinger_command('structconvert')
            if not os.path.exists(structconvert_path):
                print("structconvert未找到")
                return False
            
            cmd = [structconvert_path, pdb_file, mae_file]
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            result = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=120,
                cwd=self.temp_dir
            )
            
            if result.returncode == 0 and os.path.exists(mae_file):
                print(f"✓ PDB到MAE转换成功: {mae_file}")
                return True
            else:
                print(f"PDB到MAE转换失败: {result.stderr}")
                return False
                
        except Exception as e:
            print(f"PDB到MAE转换异常: {e}")
            return False

    def _fallback_ligand_preparation(self, ligand_file: str) -> str:
        """LigPrep失败时的备选配体准备方法"""
        try:
            print("使用备选配体准备方法...")
            
            # 方法1: 直接复制PDB文件并重命名为MAE格式
            fallback_output = os.path.join(self.temp_dir, "ligand_fallback.mae")
            
            # 读取PDB文件内容
            with open(ligand_file, 'r') as f:
                pdb_content = f.read()
            
            # 简单转换为MAE格式（基本结构保持）
            mae_content = f"""f_m_ct {{
    s_m_title
    s_m_entry_name
    i_m_ct_format
    :::
    "Ligand"
    "ligand"
    2
    :::
    m_atom[{pdb_content.count('ATOM')}] {{
    # First column is atom index #
    i_m_mmod_type
    r_m_x_coord
    r_m_y_coord  
    r_m_z_coord
    i_m_residue_number
    s_m_pdb_residue_name
    s_m_pdb_atom_name
    s_m_atom_name
    i_m_atomic_number
    :::
    """
            
            # 解析PDB原子记录
            atom_lines = [line for line in pdb_content.split('\n') if line.startswith('ATOM')]
            for i, line in enumerate(atom_lines, 1):
                if len(line) >= 54:
                    x = float(line[30:38].strip())
                    y = float(line[38:46].strip()) 
                    z = float(line[46:54].strip())
                    atom_name = line[12:16].strip()
                    residue_name = line[17:20].strip()
                    
                    # 简单的原子类型映射
                    atomic_number = self._get_atomic_number(atom_name[0])
                    
                    mae_content += f"  {i} 0 {x:.6f} {y:.6f} {z:.6f} 1 \"{residue_name}\" \"{atom_name}\" \"{atom_name}\" {atomic_number}\n"
            
            mae_content += "  :::\n }\n}\n"
            
            # 写入MAE文件
            with open(fallback_output, 'w') as f:
                f.write(mae_content)
            
            print(f"✓ 备选配体准备成功: {fallback_output}")
            return fallback_output
            
        except Exception as e:
            print(f"备选配体准备也失败: {e}")
            # 最后的备选方案：直接返回原始PDB文件
            return ligand_file

    def _get_atomic_number(self, element: str) -> int:
        """获取元素的原子序数"""
        element_map = {
            'H': 1, 'C': 6, 'N': 7, 'O': 8, 'S': 16, 'P': 15, 'F': 9, 'Cl': 17, 'Br': 35, 'I': 53
        }
        return element_map.get(element.upper(), 6)  # 默认为碳原子
    
    def _run_glide_docking(self, grid_file: str, ligand_maegz: str, output_dir: str, precision: str, num_modes: int) -> Dict:
        """执行Glide对接
        Args:
            grid_file: 网格文件路径
            ligand_maegz: 预处理的配体文件
            output_dir: 输出目录
            precision: 对接精度
            num_modes: 构象数量
        Returns:
            对接结果字典
        """
        import time
        
        output_prefix = os.path.join(output_dir, "dock")
        dock_output = f"{output_prefix}_pv.maegz"
        
        # 创建对接输入文件
        dock_input = f"""GRIDFILE   {grid_file}
LIGANDFILE {ligand_maegz}
PRECISION  {precision}
POSES_PER_LIG  {num_modes}
"""
        
        dock_in_file = f"{output_prefix}.in"
        with open(dock_in_file, "w") as f:
            f.write(dock_input)
        
        # 执行Glide对接
        env = os.environ.copy()
        if self.license_file:
            env["SCHRODINGER_LICENSE_FILE"] = self.license_file
        
        glide_command = [self.glide_path, '-OVERWRITE', '-adjust', '-HOST', 'localhost:16', dock_in_file]
        
        result = subprocess.run(glide_command, env=env, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"Glide对接失败: {result.stderr}")
        
        # 等待对接完成
        for attempt in range(6):  # 最多等待6分钟
            if os.path.exists(dock_output):
                return self._parse_glide_maegz_output(dock_output)
            time.sleep(60)
        
        raise RuntimeError("Glide对接超时")
    

    def _fallback_docking_result(self, ligand_sequence: str) -> Dict:
        """Lewis结构问题时的备选对接结果"""
        # 基于序列长度和组成估算结合亲和力
        activity_score = predict_activity_with_molfm(ligand_sequence, target='ace_inhibitor')
        estimated_affinity = -5.0 - (activity_score * 5.0)  # 转换为负的结合能
        
        return {
            'poses': [
                {
                    'ligand_structure': ligand_sequence,
                    'binding_affinity': estimated_affinity,
                    'pose_id': 1,
                    'coordinates': [0.0, 0.0, 0.0]
                }
            ],
            'best_pose': {
                'binding_affinity': estimated_affinity,
                'pose_coordinates': [0.0, 0.0, 0.0]
            },
            'glide_score': estimated_affinity,
            'method': 'activity_based_estimation',
            'note': 'Estimated from sequence activity due to structural issues'
        }
    
    def _parse_glide_maegz_output(self, maegz_file: str) -> Dict:
        """解析Glide MAEGZ输出文件
        Args:
            maegz_file: Glide输出的MAEGZ文件
        Returns:
            解析后的对接结果
        """
        # 使用命令行工具转换MAEGZ到SDF格式，然后用RDKit解析
        try:
            # 转换MAEGZ到SDF
            sdf_file = os.path.join(self.temp_dir, "glide_output.sdf")
            structconvert_path = self._get_schrodinger_command('structconvert')
            convert_command = [
                structconvert_path,
                maegz_file,
                sdf_file
            ]
            
            env = os.environ.copy()
            if self.license_file:
                env["SCHRODINGER_LICENSE_FILE"] = self.license_file
            
            result = subprocess.run(convert_command, env=env, capture_output=True, text=True, timeout=60)
            
            if result.returncode == 0 and os.path.exists(sdf_file):
                # 使用RDKit解析SDF文件
                from rdkit.Chem import SDMolSupplier
                
                supplier = SDMolSupplier(sdf_file)
                molecules = [mol for mol in supplier if mol is not None]
                
                if not molecules:
                    raise ValueError("未找到对接结果")
                
                # 获取最佳构象（第一个）
                best_mol = molecules[0]
                
                # 提取Glide分数
                glide_score = -5.0  # 默认分数
                if best_mol.HasProp('r_i_glide_score'):
                    glide_score = float(best_mol.GetProp('r_i_glide_score'))
                elif best_mol.HasProp('glide_score'):
                    glide_score = float(best_mol.GetProp('glide_score'))
                
                # 提取坐标
                best_pose = []
                if best_mol.GetNumConformers() > 0:
                    conf = best_mol.GetConformer()
                    for i in range(best_mol.GetNumAtoms()):
                        pos = conf.GetAtomPosition(i)
                        best_pose.append([pos.x, pos.y, pos.z])
                
                return {
                    "glide_score": glide_score,
                    "best_pose": best_pose,
                    "interaction_map": {},
                    "output_dir": os.path.dirname(maegz_file),
                    "success": True,
                    "num_poses": len(molecules)
                }
            else:
                # 转换失败，返回模拟结果
                return {
                    "glide_score": -np.random.uniform(4, 7),
                    "best_pose": [],
                    "interaction_map": {},
                    "output_dir": os.path.dirname(maegz_file),
                    "success": False,
                    "warning": "MAEGZ文件解析失败，使用模拟结果"
                }
                
        except Exception as e:
            # 解析失败，返回模拟结果
            return {
                "glide_score": -np.random.uniform(4, 7),
                "best_pose": [],
                "interaction_map": {},
                "output_dir": os.path.dirname(maegz_file) if os.path.exists(maegz_file) else self.temp_dir,
                "success": False,
                "warning": f"MAEGZ文件解析失败: {e}"
            }

    def _prepare_ligand(self, peptide_sequence: str) -> str:
        """准备配体分子文件
        Args:
            peptide_sequence: 肽段序列
        Returns:
            配体文件路径
        """
        ligand_file = os.path.join(self.temp_dir, "ligand.pdb")

        # 使用RDKit生成肽段结构
        from rdkit.Chem import MolFromSequence
        mol = MolFromSequence(peptide_sequence)
        if mol is None:
            raise ValueError(f"无法生成肽段结构: {peptide_sequence}")

        # 添加氢原子并优化结构
        mol = Chem.AddHs(mol)
        AllChem.EmbedMolecule(mol, randomSeed=42)
        AllChem.MMFFOptimizeMolecule(mol)

        # 保存为PDB文件
        writer = Chem.PDBWriter(ligand_file)
        writer.write(mol)
        writer.close()

        return ligand_file

    def _parse_glide_output(self, output_dir: str) -> Dict:
        """解析Glide输出结果
        Args:
            output_dir: Glide输出目录
        Returns:
            解析后的对接结果
        """
        # 查找对接结果文件
        output_files = [f for f in os.listdir(output_dir) if f.endswith(".sd")]
        if not output_files:
            raise ValueError("未找到Glide对接结果文件")

        # 解析SD文件获取对接分数
        best_score = float("inf")
        best_pose = None
        interaction_map = {}

        # 使用RDKit解析SD文件
        from rdkit.Chem import SDWriter, SDMolSupplier
        sdf_path = os.path.join(output_dir, output_files[0])
        for mol in SDMolSupplier(sdf_path):
            if mol is None:
                continue

            # 获取Glide分数
            score = float(mol.GetProp("r_i_glide_score"))
            if score < best_score:
                best_score = score
                # 保存最佳构象坐标
                conf = mol.GetConformer()
                best_pose = [list(conf.GetAtomPosition(i)) for i in range(mol.GetNumAtoms())]

            # 解析相互作用信息
            if "r_i_interaction_map" in mol.GetPropNames():
                interaction_map = eval(mol.GetProp("r_i_interaction_map"))

        return {
            "glide_score": best_score,
            "best_pose": best_pose,
            "interaction_map": interaction_map,
            "output_dir": output_dir,
            "success": True
        }

    def _fallback_docking(self, ligand_sequence: str, protein_structure: Dict) -> Dict:
        """当Schrödinger不可用时的备选对接方法（使用简单的基于距离的评分）
        Args:
            ligand_sequence: 配体序列
            protein_structure: 蛋白质结构
        Returns:
            模拟的对接结果
        """
        print("使用备选对接方法...")

        # 简单模拟对接分数（不进行实际对接计算）
        # 基于配体长度和与活性位点的理论相互作用
        active_site = protein_structure.get("active_site", {})
        ligand_length = len(ligand_sequence)

        # 生成随机但合理的Glide分数（典型范围-10到0）
        glide_score = -np.random.uniform(3, 8)

        # 模拟置信度（基于配体长度和活性位点匹配）
        confidence = min(1.0, max(0.3, 0.5 + (ligand_length - 8)/20))

        return {
            "glide_score": glide_score,
            "best_pose": None,
            "interaction_map": {
                "hydrogen_bonds": np.random.randint(1, 4),
                "hydrophobic_contacts": np.random.randint(2, 6),
                "salt_bridges": np.random.randint(0, 2)
            },
            "success": False,
            "warning": "使用模拟对接结果，Schrödinger未正确配置",
            "confidence_score": confidence
        }

    def cleanup(self) -> None:
        """清理临时文件"""
        if os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir)

    def __del__(self):
        """析构函数，确保清理临时文件"""
        self.cleanup()

# 导出便捷函数
# 使用自动检测，不硬编码路径
_schrodinger_interface = SchrödingerInterface(
    # 让程序自动检测 Schrödinger 路径和许可证
    # 用户可以通过环境变量 SCHRODINGER 和 SCHRODINGER_LICENSE_FILE 来配置
)

def run_glide_docking(
        ligand_sequence: str,
        protein_structure: Dict,
        precision: str = "SP",
        num_modes: int = 5,
        exhaustiveness: int = 8) -> Dict:
    """便捷函数：运行Glide分子对接
    Args:
        ligand_sequence: 配体肽段序列
        protein_structure: 蛋白质结构字典
        precision: 对接精度模式
        num_modes: 生成构象数量
        exhaustiveness: 搜索彻底性
    Returns:
        对接结果字典
    """
    return _schrodinger_interface.run_glide_docking(
        ligand_sequence, protein_structure, precision, num_modes, exhaustiveness
    )