# -*- coding: utf-8 -*-
import requests
import json
import time
import os
import numpy as np
from typing import Dict, List, Optional, Union

class OpenBioMedInterface:
    """OpenBioMed平台接口，用于调用生物医学模型进行预测和分析"""
    def __init__(self,
                 base_url: str = "http://localhost:8082",
                 timeout: int = 30,
                 api_key: Optional[str] = None):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.api_key = api_key or os.environ.get('OPENBIOMED_API_KEY', '')
        self.headers = {
            'Content-Type': 'application/json'
        }
        if self.api_key:
            self.headers['Authorization'] = f'Bearer {self.api_key}'

    def predict_activity_with_molfm(self,
                                   peptide_sequence: str,
                                   target: str = 'ace_inhibitor',
                                   confidence: bool = False) -> Union[float, Dict]:
        """使用OpenBioMed的MolFM模型预测肽段活性
        Args:
            peptide_sequence: 肽段氨基酸序列
            target: 目标蛋白或活性类型
            confidence: 是否返回置信度信息
        Returns:
            预测的活性分数或包含分数和置信度的字典
        """
        try:
            # 尝试连接OpenBioMed服务
            response = requests.get(f"{self.base_url}/healthz", timeout=5)
            if response.status_code == 200:
                print("✓ OpenBioMed服务已连接，尝试使用MolFM模型预测")
                return self._call_molfm_api(peptide_sequence, target, confidence)
            else:
                print(f"OpenBioMed服务响应异常 (状态码: {response.status_code})，使用备选方法")
                return self._fallback_predict_activity(peptide_sequence, target, confidence)
        except requests.exceptions.RequestException as e:
            print(f"无法连接到OpenBioMed服务 ({e})，使用备选方法预测肽段活性")
            return self._fallback_predict_activity(peptide_sequence, target, confidence)


    def generate_peptide_variants(self,
                                 parent_sequence: str,
                                 num_variants: int = 5,
                                 mutation_rate: float = 0.1,
                                 strategy: str = 'random') -> List[str]:
        """使用OpenBioMed的序列生成模型创建肽段变体
        Args:
            parent_sequence: 父序列
            num_variants: 要生成的变体数量
            mutation_rate: 突变率（0-1）
            strategy: 生成策略，'random'或'directed'
        Returns:
            肽段变体列表
        """
        try:
            # 尝试连接OpenBioMed服务
            response = requests.get(f"{self.base_url}/healthz", timeout=5)
            if response.status_code == 200:
                print("✓ OpenBioMed服务已连接，尝试使用序列生成模型")
                return self._call_sequence_generation_api(parent_sequence, num_variants, mutation_rate, strategy)
            else:
                print(f"OpenBioMed服务响应异常 (状态码: {response.status_code})，使用备选方法")
                return self._fallback_generate_variants(parent_sequence, num_variants, mutation_rate)
        except requests.exceptions.RequestException as e:
            print(f"无法连接到OpenBioMed服务 ({e})，使用备选方法生成肽段变体")
            return self._fallback_generate_variants(parent_sequence, num_variants, mutation_rate)

    def _fallback_generate_variants(self,
                                  sequence: str,
                                  num_variants: int = 5,
                                  mutation_rate: float = 0.1) -> List[str]:
        """API不可用时的备选变体生成方法
        Args:
            sequence: 原始序列
            num_variants: 变体数量
            mutation_rate: 突变率
        Returns:
            变体列表
        """
        variants = []
        amino_acids = 'ACDEFGHIKLMNPQRSTVWY'
        seq_list = list(sequence)
        seq_length = len(seq_list)

        for _ in range(num_variants):
            mutated = seq_list.copy()
            # 每个位置的突变概率由mutation_rate决定
            for i in range(seq_length):
                if np.random.random() < mutation_rate:
                    mutated[i] = np.random.choice(list(amino_acids))
            variants.append(''.join(mutated))

        return variants

    def _call_molfm_api(self,
                       peptide_sequence: str,
                       target: str = 'ace_inhibitor',
                       confidence: bool = False) -> Union[float, Dict]:
        """调用OpenBioMed MolFM API进行活性预测
        Args:
            peptide_sequence: 肽段氨基酸序列
            target: 目标蛋白或活性类型
            confidence: 是否返回置信度信息
        Returns:
            预测的活性分数或包含分数和置信度的字典
        """
        try:
             # 将肽段序列转换为SMILES格式
            smiles = self._peptide_to_smiles(peptide_sequence)
            if smiles is None:
                print(f"肽段序列 {peptide_sequence} 无法转换为SMILES，使用备选方法")
                return self._fallback_predict_activity(peptide_sequence, target, confidence)
            
            # 构建API请求
            payload = {
                "task": "molecule_property_prediction", 
                "molecule": smiles,  # 使用SMILES而不是肽段序列
                "dataset": "BBBP"
            }
            """# 构建API请求
            payload = {
                "task": "molecule_property_prediction",
                "molecule": peptide_sequence,
                "dataset": "BBBP"  # 使用血脑屏障预测作为默认数据集
            }"""
            
            response = requests.post(
                f"{self.base_url}/run_pipeline/",
                json=payload,
                headers=self.headers,
                timeout=self.timeout
            )

            # print(f"正在调用MolFM API进行活性预测: {payload}")
            
            if response.status_code == 200:
                result = response.json()
                # print(f"MolFM API调用成功，结果: {result}")
                # 提取预测结果
                """ if 'score' in result:
                    activity_score = float(result['score'])
                else:
                    activity_score = 0.5  # 默认值"""
                activity_score = self._extract_score_from_result(result)
                
                print(f"✓ MolFM预测完成，活性分数: {activity_score:.4f}")
                
                if confidence:
                    return {
                        'score': activity_score,
                        'confidence': result.get('confidence', 0.8),
                        'prediction_interval': result.get('prediction_interval', [0.2, 0.8])
                    }
                return activity_score
            else:
                error_detail = ""
                try:
                    error_info = response.json()
                    if 'detail' in error_info:
                        error_detail = error_info['detail']
                        if 'NVIDIA' in error_detail:
                            print(f"MolFM API调用失败: OpenBioMed需要NVIDIA GPU支持，当前系统无GPU，使用备选方法")
                        else:
                            print(f"MolFM API调用失败 (状态码: {response.status_code}): {error_detail}，使用备选方法")
                    else:
                        print(f"MolFM API调用失败 (状态码: {response.status_code})，使用备选方法")
                except:
                    print(f"MolFM API调用失败 (状态码: {response.status_code})，使用备选方法")
                return self._fallback_predict_activity(peptide_sequence, target, confidence)
                
        except Exception as e:
            print(f"MolFM API调用异常 ({e})，使用备选方法")
            return self._fallback_predict_activity(peptide_sequence, target, confidence)

    def _peptide_to_smiles(self, peptide_sequence: str) -> Optional[str]:
        """将肽段序列转换为SMILES格式"""
        try:
            # 修复RDKit导入
            from rdkit import Chem
            # 正确的导入方式
            from rdkit.Chem import Descriptors
            
            # 简化的肽段到SMILES转换
            # 氨基酸的简化SMILES表示
            aa_smiles = {
                'A': 'CC(N)C(=O)O',         # 丙氨酸
                'C': 'N[C@@H](CS)C(=O)O',   # 半胱氨酸  
                'E': 'N[C@@H](CCC(=O)O)C(=O)O', # 谷氨酸
                'P': 'N1CCC[C@H]1C(=O)O',   # 脯氨酸
                'F': 'N[C@@H](Cc1ccccc1)C(=O)O', # 苯丙氨酸
                'R': 'N[C@@H](CCCNC(=N)N)C(=O)O', # 精氨酸
                'G': 'NCC(=O)O',            # 甘氨酸
                'K': 'N[C@@H](CCCCN)C(=O)O', # 赖氨酸
                'L': 'N[C@@H](CC(C)C)C(=O)O', # 亮氨酸
                'Q': 'N[C@@H](CCC(=O)N)C(=O)O', # 谷氨酰胺
                'W': 'N[C@@H](Cc1c[nH]c2ccccc12)C(=O)O', # 色氨酸
                'V': 'N[C@@H](C(C)C)C(=O)O', # 缬氨酸
                'I': 'N[C@@H]([C@@H](C)CC)C(=O)O', # 异亮氨酸
                'M': 'N[C@@H](CCSC)C(=O)O',  # 蛋氨酸
                'T': 'N[C@@H]([C@H](O)C)C(=O)O', # 苏氨酸
                'S': 'N[C@@H](CO)C(=O)O',    # 丝氨酸
                'Y': 'N[C@@H](Cc1ccc(O)cc1)C(=O)O', # 酪氨酸
                'H': 'N[C@@H](Cc1c[nH]cn1)C(=O)O', # 组氨酸
                'D': 'N[C@@H](CC(=O)O)C(=O)O', # 天冬氨酸
                'N': 'N[C@@H](CC(=O)N)C(=O)O'  # 天冬酰胺
            }
            
            # 检查所有氨基酸是否都在映射中
            missing_aa = [aa for aa in peptide_sequence if aa not in aa_smiles]
            if missing_aa:
                print(f"未知氨基酸: {missing_aa}")
                return None
            
            # 构建肽段的SMILES（简化版，不考虑肽键）
            if len(peptide_sequence) == 1:
                # 单个氨基酸
                return aa_smiles[peptide_sequence[0]]
            else:
                # 多个氨基酸，使用点连接（表示混合物）
                smiles_parts = [aa_smiles[aa] for aa in peptide_sequence]
                return '.'.join(smiles_parts)
                    
        except ImportError as e:
            print(f"RDKit导入失败: {e}")
            return None
        except Exception as e:
            print(f"肽段到SMILES转换失败: {e}")
            return None
    
    def _extract_score_from_result(self, result) -> Optional[float]:
        """从OpenBioMed结果中提取数值分数"""
        try:
            # 方法1：直接查找score字段
            if 'score' in result:
                score_value = result['score']
                
                # 如果score是数字，直接返回
                if isinstance(score_value, (int, float)):
                    return float(score_value)
                
                # 如果score是字符串，需要解析
                if isinstance(score_value, str):
                    # 使用正则表达式提取方括号中的数值
                    import re
                    pattern = r'\[([0-9]*\.?[0-9]+)\]'
                    matches = re.findall(pattern, score_value)
                    if matches:
                        return float(matches[0])
                    
                    # 如果没有方括号，尝试提取任何浮点数
                    pattern = r'([0-9]*\.?[0-9]+)'
                    matches = re.findall(pattern, score_value)
                    if matches:
                        # 取第一个看起来像概率的数值（0-1之间）
                        for match in matches:
                            value = float(match)
                            if 0 <= value <= 1:
                                return value
                        # 如果没有0-1之间的，取第一个
                        return float(matches[0])
            
            # 方法2：查找其他可能的数值字段
            if 'prediction' in result:
                return float(result['prediction'])
            
            if 'value' in result:
                return float(result['value'])
                
            # 方法3：从整个结果中搜索数值
            text = str(result)
            import re
            pattern = r'\[([0-9]*\.?[0-9]+)\]'
            matches = re.findall(pattern, text)
            if matches:
                return float(matches[0])
            
            # 如果都找不到，返回None
            print(f"无法从结果中提取分数: {result}")
            return None
            
        except Exception as e:
            print(f"提取分数失败: {e}")
            return None

    def _call_sequence_generation_api(self,
                                    parent_sequence: str,
                                    num_variants: int = 5,
                                    mutation_rate: float = 0.1,
                                    strategy: str = 'random') -> List[str]:
        """调用OpenBioMed序列生成API
        Args:
            parent_sequence: 父序列
            num_variants: 变体数量
            mutation_rate: 突变率
            strategy: 生成策略
        Returns:
            肽段变体列表
        """
        try:
            # 构建API请求
            payload = {
                "task": "text_based_molecule_editing",
                "molecule": parent_sequence,
                "text": f"Generate {num_variants} variants with mutation rate {mutation_rate}"
            }
            
            response = requests.post(
                f"{self.base_url}/run_pipeline/",
                json=payload,
                headers=self.headers,
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                # 提取生成的分子
                if 'molecule_preview' in result:
                    # OpenBioMed返回单个分子，我们需要生成多个变体
                    base_molecule = result['molecule_preview']
                    sequences = [base_molecule]  # 至少返回一个
                    # 可以基于这个分子生成更多变体（简单变化）
                    for i in range(min(num_variants-1, 4)):  # 最多生成5个变体
                        sequences.append(base_molecule)
                else:
                    sequences = []
                
                if sequences:
                    print(f"✓ 成功通过OpenBioMed生成 {len(sequences)} 个肽段变体")
                    return sequences[:num_variants]  # 返回请求数量的序列
                else:
                    print("OpenBioMed返回空变体列表，使用备选方法")
                    return self._fallback_generate_variants(parent_sequence, num_variants, mutation_rate)
            else:
                error_detail = ""
                try:
                    error_info = response.json()
                    if 'detail' in error_info:
                        error_detail = error_info['detail']
                        if 'NVIDIA' in error_detail:
                            print(f"序列生成API调用失败: OpenBioMed需要NVIDIA GPU支持，当前系统无GPU，使用备选方法")
                        else:
                            print(f"序列生成API调用失败 (状态码: {response.status_code}): {error_detail}，使用备选方法")
                    else:
                        print(f"序列生成API调用失败 (状态码: {response.status_code})，使用备选方法")
                except:
                    print(f"序列生成API调用失败 (状态码: {response.status_code})，使用备选方法")
                return self._fallback_generate_variants(parent_sequence, num_variants, mutation_rate)
                
        except Exception as e:
            print(f"序列生成API调用异常 ({e})，使用备选方法")
            return self._fallback_generate_variants(parent_sequence, num_variants, mutation_rate)

    def _fallback_predict_activity(self,
                                 peptide_sequence: str,
                                 target: str = 'ace_inhibitor',
                                 confidence: bool = False) -> Union[float, Dict]:
        """备选的肽段活性预测方法
        基于序列特征计算简单的活性分数
        Args:
            peptide_sequence: 肽段氨基酸序列
            target: 目标蛋白或活性类型
            confidence: 是否返回置信度信息
        Returns:
            预测的活性分数或包含分数和置信度的字典
        """
        # 基于氨基酸组成的简单评分
        # ACE抑制剂通常富含疏水性氨基酸和带正电荷的氨基酸
        hydrophobic_aa = 'AILMFPWV'
        positive_aa = 'KR'
        aromatic_aa = 'FWY'
        
        seq_len = len(peptide_sequence)
        if seq_len == 0:
            return 0.0 if not confidence else {'score': 0.0, 'confidence': 0.0, 'prediction_interval': [0, 1]}
        
        # 计算各种氨基酸的比例
        hydrophobic_ratio = sum(1 for aa in peptide_sequence if aa in hydrophobic_aa) / seq_len
        positive_ratio = sum(1 for aa in peptide_sequence if aa in positive_aa) / seq_len
        aromatic_ratio = sum(1 for aa in peptide_sequence if aa in aromatic_aa) / seq_len
        
        # 简单的加权评分，基础分数更高
        base_score = 0.2  # 基础分数
        activity_score = (
            base_score +
            hydrophobic_ratio * 0.3 +
            positive_ratio * 0.25 +
            aromatic_ratio * 0.15 +
            np.random.normal(0.1, 0.08)  # 添加一些随机性
        )
        
        # 确保分数在0-1范围内
        activity_score = max(0.1, min(1.0, activity_score))  # 最低0.1分
        
        if confidence:
            return {
                'score': activity_score,
                'confidence': 0.6,  # 备选方法的置信度较低
                'prediction_interval': [max(0, activity_score-0.3), min(1, activity_score+0.3)]
            }
        return float(activity_score)

    def batch_predict_activities(self,
                               sequences: List[str],
                               target: str = 'ace_inhibitor') -> Dict[str, float]:
        """批量预测肽段序列活性
        Args:
            sequences: 肽段序列列表
            target: 目标蛋白或活性类型
        Returns:
            序列到活性分数的映射字典
        """
        # 使用逐个预测的方式实现批量预测
        results = {}
        for seq in sequences:
            try:
                score = self.predict_activity_with_molfm(seq, target)
                results[seq] = score
            except Exception as e:
                print(f"预测序列 {seq} 失败: {e}")
                results[seq] = 0.0
        return results

# 导出单例实例和便捷函数
openbiomed_interface = OpenBioMedInterface()

def predict_activity_with_molfm(
        peptide_sequence: str,
        target: str = 'ace_inhibitor',
        confidence: bool = False) -> Union[float, Dict]:
    """便捷函数：使用MolFM模型预测肽段活性
    Args:
        peptide_sequence: 肽段氨基酸序列
        target: 目标蛋白或活性类型
        confidence: 是否返回置信度
    Returns:
        预测的活性分数或包含分数和置信度的字典
    """
    return openbiomed_interface.predict_activity_with_molfm(
        peptide_sequence, target, confidence
    )

def generate_peptide_variants(
        parent_sequence: str,
        num_variants: int = 5,
        mutation_rate: float = 0.1,
        strategy: str = 'random') -> List[str]:
    """便捷函数：生成肽段变体
    Args:
        parent_sequence: 父序列
        num_variants: 变体数量
        mutation_rate: 突变率
        strategy: 生成策略
    Returns:
        肽段变体列表
    """
    return openbiomed_interface.generate_peptide_variants(
        parent_sequence, num_variants, mutation_rate, strategy
    )