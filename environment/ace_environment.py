# -*- coding: utf-8 -*-
# 智能体环境与交互模块
# 工程师: 杜杨洋, 文重
import numpy as np
from typing import Dict, List, Tuple
from .base_environment import BaseEnvironment
from interfaces.openbiomed_interface import predict_activity_with_molfm, generate_peptide_variants
from interfaces.schrodinger_interface import run_glide_docking
from interfaces.pdb_database_interface import fetch_ace_structure

class ACEEnvironment(BaseEnvironment):
    """ACE抑制酶配体研发环境，实现具体的配体优化流程"""
    """def __init__(self, peptide_library: List[str], ace_pdb_id: str = "1O8A", initial_state: Dict = None):
        super().__init__(peptide_library, initial_state)
        self.ace_structure = fetch_ace_structure(ace_pdb_id)  # 获取ACE酶结构
        self.docking_results_history = []  # 对接结果历史
        self.activity_scores_history = []  # 活性分数历史"""
    def __init__(self, peptide_library: List[str], ace_structure: Dict = None, ace_pdb_id: str = "4APH", initial_state: Dict = None):
        super().__init__(peptide_library, initial_state)
        
        # 优先使用传入的结构，否则获取指定PDB ID的结构
        if ace_structure:
            self.ace_structure = ace_structure
            self.ace_pdb_id = ace_pdb_id
        else:
            self.ace_structure = fetch_ace_structure(ace_pdb_id)
            self.ace_pdb_id = ace_pdb_id
            
        self.docking_results_history = []  # 对接结果历史
        self.activity_scores_history = []  # 活性分数历史

    def _default_initial_state(self) -> Dict:
        """ACE环境特定的初始状态"""
        base_state = super()._default_initial_state()
        # 自动选择第一个肽段作为初始配体
        initial_ligand = self.peptide_library[0] if self.peptide_library else None
        initial_activity = 0.0
        if initial_ligand:
            try:
                initial_activity = predict_activity_with_molfm(initial_ligand, target='ace_inhibitor')
            except:
                initial_activity = 0.0
        
        return {
            **base_state,
            'current_ligand_sequence': initial_ligand,
            'activity_score': initial_activity,
            'glide_score': None,
            'ic50_value': None,
            'docking_pose': None,
            'mutation_history': [],
            'library_size': len(self.peptide_library)
        }

    def _execute_action(self, action: Dict):
        """执行智能体动作，实现配体选择、预测、对接和优化流程"""
        action_type = action.get('type')

        if action_type == 'select_ligand':
            # 从肽段库选择配体
            library_idx = action.get('library_index', self.state['library_index'])
            if 0 <= library_idx < len(self.peptide_library):
                self.state['current_ligand_sequence'] = self.peptide_library[library_idx]
                self.state['library_index'] = library_idx
                # 预测活性
                self.state['activity_score'] = predict_activity_with_molfm(
                    self.state['current_ligand_sequence'],
                    target='ace_inhibitor'
                )
                self.activity_scores_history.append(self.state['activity_score'])

        elif action_type == 'dock_ligand':
            # 执行分子对接
            if self.state['current_ligand_sequence']:
                docking_result = run_glide_docking(
                    ligand_sequence=self.state['current_ligand_sequence'],
                    protein_structure=self.ace_structure,
                    precision='SP'  # Standard Precision模式
                )
                self.state['glide_score'] = docking_result.get('glide_score')
                self.state['docking_pose'] = docking_result.get('best_pose')
                self.docking_results_history.append(docking_result)

        elif action_type == 'mutate_ligand':
            # 突变优化配体序列
            if self.state.get('current_ligand_sequence'):
                seq_len = len(self.state['current_ligand_sequence'])
                mutation_pos = action.get('position')
                mutation_aa = action.get('amino_acid', self._random_amino_acid())

                # 确保突变位置有效
                if mutation_pos is not None and mutation_pos < seq_len:
                    ligand_list = list(self.state['current_ligand_sequence'])
                    original_aa = ligand_list[mutation_pos]
                    ligand_list[mutation_pos] = mutation_aa
                    new_sequence = ''.join(ligand_list)

                    # 更新状态
                    self.state['mutation_history'].append({
                        'position': mutation_pos,
                        'from': original_aa,
                        'to': mutation_aa,
                        'sequence': new_sequence
                    })
                    self.state['current_ligand_sequence'] = new_sequence
                    # 重新预测活性
                    self.state['activity_score'] = predict_activity_with_molfm(
                        new_sequence,
                        target='ace_inhibitor'
                    )
                    self.activity_scores_history.append(self.state['activity_score'])
                else:
                    # 如果没有提供有效位置，则不执行任何操作或记录警告
                    pass

        elif action_type == 'optimize_design':
            # 使用OpenBioMed生成优化变体
            if self.state['current_ligand_sequence']:
                variants = generate_peptide_variants(self.state['current_ligand_sequence'], num_variants=5, mutation_rate=0.2, strategy='directed')
                # 选择最佳变体（基于快速活性预测）
                scores = [predict_activity_with_molfm(var, target='ace_inhibitor') for var in variants]
                best_idx = np.argmax(scores)
                self.state['current_ligand_sequence'] = variants[best_idx]
                self.state['activity_score'] = scores[best_idx]
                self.activity_scores_history.append(self.state['activity_score'])
                self.state['mutation_history'].append({'type': 'optimization', 'variants_generated': len(variants)})

    def _calculate_reward(self) -> float:
        reward = 0.0

        # 活性分数奖励
        if self.state['activity_score'] is not None:
            reward += self.state['activity_score'] * 5.0

        # Glide对接分数奖励
        if self.state['glide_score'] is not None:
            normalized_glide = np.clip((-self.state['glide_score']) / 10.0, 0, 1)
            reward += normalized_glide * 3.0

        # IC50值模拟（基于活性分数估算）
        if self.state['activity_score'] is not None:
            # 模拟IC50: 假设活性分数越高，IC50越低（指数关系）
            self.state['ic50_value'] = 1e-6 * (1 - self.state['activity_score']) ** 2 + 1e-9
            p_ic50 = -np.log10(self.state['ic50_value'])
            normalized_ic50 = np.clip((p_ic50 - 6) / 3.0, 0, 1)
            reward += normalized_ic50 * 2.0

        # 历史改进奖励
        if len(self.activity_scores_history) >= 2:
            score_improvement = self.activity_scores_history[-1] - self.activity_scores_history[-2]
            reward += max(0, score_improvement * 10.0)

        return round(reward, 4)

    def _random_amino_acid(self) -> str:
        """返回随机氨基酸残基"""
        amino_acids = 'ACDEFGHIKLMNPQRSTVWY'
        return amino_acids[np.random.randint(len(amino_acids))]

    def get_docking_visualization_data(self) -> Dict:
        """获取对接结果可视化数据"""
        if not self.docking_results_history:
            return {}
        latest_docking = self.docking_results_history[-1]
        return {
            'ligand_sequence': self.state['current_ligand_sequence'],
            'glide_score': latest_docking.get('glide_score'),
            'interaction_map': latest_docking.get('interaction_map'),
            'pose_coordinates': latest_docking.get('best_pose')
        }

    def export_optimization_history(self) -> Dict:
        """导出优化历史数据"""
        return {
            'sequence_history': [self.state['current_ligand_sequence']] + [
                mut['sequence'] for mut in self.state['mutation_history']
            ] if self.state['mutation_history'] else [],
            'activity_scores': self.activity_scores_history,
            'glide_scores': [d.get('glide_score') for d in self.docking_results_history],
            'mutation_records': self.state['mutation_history']
        }