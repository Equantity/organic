import requests
import os
from typing import Optional, Dict
from Bio.PDB import PDBParser, PPBuilder
from Bio import SeqIO
from io import StringIO

class PDBInterface:
    """PDB数据库交互接口，用于获取和处理蛋白质结构数据"""
    def __init__(self, cache_dir: str = "./pdb_cache"):
        self.base_url = "https://files.rcsb.org/download/"
        self.cache_dir = cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)

    def fetch_ace_structure(self, pdb_id: str, chain_id: str = "A") -> Dict:
        """获取ACE酶结构并提取相关信息
        Args:
            pdb_id: PDB数据库ID
            chain_id: 要提取的蛋白质链ID
        Returns:
            包含结构信息的字典
        """
        pdb_file = self._download_pdb(pdb_id)
        if not pdb_file:
            raise ValueError(f"无法获取PDB ID: {pdb_id}的结构数据")

        # 解析PDB文件
        parser = PDBParser(QUIET=True)
        structure = parser.get_structure(pdb_id, pdb_file)
        model = structure[0]  # 获取第一个模型
        chain = model[chain_id]  # 获取指定链

        # 提取序列
        ppb = PPBuilder()
        sequences = []
        for pp in ppb.build_peptides(chain):
            sequences.append(str(pp.get_sequence()))
        full_sequence = ''.join(sequences)

        # 获取活性位点信息（ACE酶的活性位点通常包含His353, Glu229, Asp358等残基）
        active_site_residues = self._identify_active_site(chain)

        return {
            "pdb_id": pdb_id,
            "chain_id": chain_id,
            "sequence": full_sequence,
            "structure": structure,
            "active_site": active_site_residues,
            "file_path": pdb_file
        }

    def _download_pdb(self, pdb_id: str) -> Optional[str]:
        """下载PDB文件并缓存
        Args:
            pdb_id: PDB数据库ID
        Returns:
            本地缓存文件路径，若下载失败则返回None
        """
        pdb_id = pdb_id.lower()
        cache_file = os.path.join(self.cache_dir, f"{pdb_id}.pdb")

        # 检查缓存
        if os.path.exists(cache_file):
            return cache_file

        # 下载PDB文件
        url = f"{self.base_url}{pdb_id}.pdb"
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()

            # 保存到缓存
            with open(cache_file, "w") as f:
                f.write(response.text)
            return cache_file
        except requests.exceptions.RequestException as e:
            print(f"PDB下载失败: {e}")
            return None

    def _identify_active_site(self, chain) -> Dict:
        """识别ACE酶活性位点残基
        Args:
            chain: 蛋白质链对象
        Returns:
            活性位点残基信息字典
        """
        # ACE酶活性位点已知残基编号（基于PDB ID: 1O8A）
        active_site_residue_numbers = [353, 229, 358, 513, 415, 281]
        active_site = {}

        for residue in chain:
            res_id = residue.get_id()[1]
            if res_id in active_site_residue_numbers:
                res_name = residue.get_resname()
                # 获取CA原子坐标
                if 'CA' in residue:
                    ca_atom = residue['CA']
                    coordinates = ca_atom.get_coord().tolist()
                    active_site[res_id] = {
                        "residue_name": res_name,
                        "coordinates": coordinates
                    }

        return active_site

    def get_ligand_structures(self, pdb_id: str) -> Dict:
        """获取PDB结构中的配体信息
        Args:
            pdb_id: PDB数据库ID
        Returns:
            配体信息字典
        """
        pdb_file = self._download_pdb(pdb_id)
        if not pdb_file:
            return {}

        ligands = {}
        with open(pdb_file, 'r') as f:
            for line in f:
                if line.startswith('HETATM') and line[17:20].strip() != 'HOH':  # 排除水分子
                    ligand_id = line[17:20].strip()
                    if ligand_id not in ligands:
                        ligands[ligand_id] = {
                            'name': line[17:20].strip(),
                            'chain': line[21],
                            'residue_number': int(line[22:26]),
                            'description': line[30:38].strip()
                        }
        return ligands

# 导出单例实例和便捷函数
pdb_interface = PDBInterface()

def fetch_ace_structure(pdb_id: str = "1O8A", chain_id: str = "A") -> Dict:
    """便捷函数：获取ACE酶结构
    Args:
        pdb_id: PDB数据库ID
        chain_id: 蛋白质链ID
    Returns:
        包含结构信息的字典
    """
    return pdb_interface.fetch_ace_structure(pdb_id, chain_id)

def get_ace_ligands(pdb_id: str = "1O8A") -> Dict:
    """便捷函数：获取ACE酶结构中的配体信息
    Args:
        pdb_id: PDB数据库ID
    Returns:
        配体信息字典
    """
    return pdb_interface.get_ligand_structures(pdb_id)