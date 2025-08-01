import numpy as np
import random
from typing import Dict, List, Tuple, Optional
from environment.ace_environment import ACEEnvironment
import os
class ACAgent:
    """ACE抑制酶配体研发智能体，实现自主决策逻辑"""
    def __init__(
            self,
            state_dim: int,
            action_dim: int,
            epsilon: float = 0.9,
            epsilon_decay: float = 0.995,
            epsilon_min: float = 0.1,
            alpha: float = 0.1,
            gamma: float = 0.95
    ):
        """初始化智能体
        Args:
            state_dim: 状态维度
            action_dim: 动作维度
            epsilon: 探索率
            epsilon_decay: 探索率衰减系数
            epsilon_min: 最小探索率
            alpha: 学习率
            gamma: 折扣因子
        """
        self.state_dim = state_dim
        self.action_dim = action_dim
        self.epsilon = epsilon
        self.epsilon_decay = epsilon_decay
        self.epsilon_min = epsilon_min
        self.alpha = alpha
        self.gamma = gamma

        # Q表初始化（状态-动作值函数）
        self.q_table = self._initialize_q_table()

        # 动作空间定义
        self.action_space = self._define_action_space()

    def _initialize_q_table(self) -> Dict:
        """初始化Q表"""
        return {
            'select_ligand': np.zeros(100),  # 假设有100个配体可供选择
            'dock_ligand': np.zeros(1),      # 对接动作
            'mutate_ligand': np.zeros(20)    # 20个可能的突变位置
        }

    def _define_action_space(self) -> List[Dict]:
        """定义动作空间"""

        return [
            {'type': 'select_ligand', 'description': '从肽段库选择配体'},
            {'type': 'dock_ligand', 'description': '执行分子对接'},
            {'type': 'mutate_ligand', 'description': '突变优化配体序列'}
        ]

    def choose_action(self, state: Dict) -> Tuple[Dict, int]:
        """基于当前状态选择动作
        Args:
            state: 当前环境状态
        Returns:
            action: 选择的动作
            action_index: 动作索引
        """
        # 获取实际的肽段库大小
        library_size = state.get('library_size', 15)  # 默认15个肽段
        
        # 基于epsilon-greedy策略选择动作
        if np.random.rand() < self.epsilon:
            # 探索：随机选择动作
            action_type_idx = np.random.choice(len(self.action_space))
            action_type = self.action_space[action_type_idx]['type']
        else:
            # 利用：选择Q值最高的动作
            action_values = {
                'select_ligand': np.max(self.q_table['select_ligand'][:library_size]),
                'dock_ligand': np.max(self.q_table['dock_ligand']),
                'mutate_ligand': np.max(self.q_table['mutate_ligand'])
            }
            action_type = max(action_values, key=action_values.get)
            action_type_idx = next(i for i, a in enumerate(self.action_space) if a['type'] == action_type)

        # 根据动作类型生成具体动作参数
        action = {'type': action_type}
        if action_type == 'select_ligand':
            # 选择配体库索引，确保在有效范围内
            if np.random.rand() < self.epsilon:
                # 随机选择
                ligand_idx = np.random.randint(library_size)
            else:
                # 选择Q值最高的配体（在有效范围内）
                ligand_idx = np.argmax(self.q_table['select_ligand'][:library_size])
            action['library_index'] = ligand_idx
            action_index = ligand_idx

        elif action_type == 'mutate_ligand':
            # 确保当前有配体序列才能进行突变
            if state.get('current_ligand_sequence'):
                seq_len = len(state['current_ligand_sequence'])
                # 选择突变位置，确保在序列长度范围内
                if np.random.rand() < self.epsilon:
                    # 随机选择位置
                    pos_idx = np.random.randint(seq_len)
                else:
                    # 选择Q值最高的位置（在有效范围内）
                    pos_idx = np.argmax(self.q_table['mutate_ligand'][:seq_len])
                action['position'] = pos_idx
                # 随机选择氨基酸（简化处理）
                action['amino_acid'] = random.choice('ACDEFGHIKLMNPQRSTVWY')
                action_index = pos_idx
            else:
                # 如果没有配体，则选择一个新配体
                action['type'] = 'select_ligand'
                ligand_idx = np.random.randint(library_size)
                action['library_index'] = ligand_idx
                action_index = ligand_idx

        else:  # dock_ligand
            action_index = 0

        return action, action_index

    def learn(self,
             state: Dict,
             action: Dict,
             reward: float,
             next_state: Dict,
             action_index: int) -> None:
        """学习并更新Q表
        Args:
            state: 当前状态
            action: 执行的动作
            reward: 获得的奖励
            next_state: 下一个状态
            action_index: 动作索引
        """
        action_type = action['type']

        # 获取当前Q值
        current_q = self.q_table[action_type][action_index]

        # 获取下一个状态的最大Q值
        next_max_q = 0
        if action_type == 'select_ligand':
            next_max_q = np.max(self.q_table['dock_ligand'])
        elif action_type == 'dock_ligand':
            next_max_q = max(np.max(self.q_table['mutate_ligand']), np.max(self.q_table['select_ligand']))
        elif action_type == 'mutate_ligand':
            next_max_q = np.max(self.q_table['dock_ligand'])

        # 更新Q值
        new_q = current_q + self.alpha * (reward + self.gamma * next_max_q - current_q)
        self.q_table[action_type][action_index] = new_q

        # 衰减epsilon
        if self.epsilon > self.epsilon_min:
            self.epsilon *= self.epsilon_decay

    def save_policy(self, file_path: str) -> None:
        """保存策略（Q表）
        Args:
            file_path: 保存路径
        """
        import pickle
        with open(file_path, 'wb') as f:
            pickle.dump(self.q_table, f)

    def load_policy(self, file_path: str) -> None:
        """加载策略（Q表）
        Args:
            file_path: 文件路径
        """
        import pickle
        if os.path.exists(file_path):
            with open(file_path, 'rb') as f:
                self.q_table = pickle.load(f)

    def get_learning_status(self) -> Dict:
        """获取学习状态信息"""
        return {
            'epsilon': self.epsilon,
            'avg_q_values': {
                'select_ligand': np.mean(self.q_table['select_ligand']),
                'dock_ligand': np.mean(self.q_table['dock_ligand']),
                'mutate_ligand': np.mean(self.q_table['mutate_ligand'])
            },
            'max_q_values': {
                'select_ligand': np.max(self.q_table['select_ligand']),
                'dock_ligand': np.max(self.q_table['dock_ligand']),
                'mutate_ligand': np.max(self.q_table['mutate_ligand'])
            }
        }