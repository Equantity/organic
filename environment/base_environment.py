import numpy as np
from typing import Dict, List, Tuple

class BaseEnvironment:
    """智能体运行环境基类，模拟ACE抑制酶配体研发场景"""
    def __init__(self, peptide_library: List[str], initial_state: Dict = None):
        self.peptide_library = peptide_library
        self.state = initial_state or self._default_initial_state()
        self.step_count = 0
        self.max_steps = 100  # 最大迭代步数
        self.done = False

    def _default_initial_state(self) -> Dict:
        """默认初始状态"""
        return {
            'current_ligand_sequence': None,
            'activity_score': 0.0,
            'docking_result': None,
            'optimization_history': [],
            'library_index': 0
        }

    def reset(self) -> Dict:
        """重置环境到初始状态"""
        self.state = self._default_initial_state()
        self.step_count = 0
        self.done = False
        return self.state

    def step(self, action: Dict) -> Tuple[Dict, float, bool]:
        """执行一步环境交互
        Args:
            action: 智能体选择的动作
        Returns:
            state: 新的环境状态
            reward: 奖励值
            done: 是否结束
        """
        if self.done or self.step_count >= self.max_steps:
            return self.state, 0.0, True

        # 执行动作（此处为抽象方法，需在子类中实现具体逻辑）
        self._execute_action(action)

        # 计算奖励
        reward = self._calculate_reward()

        # 更新状态
        self.step_count += 1
        # 移除自动终止逻辑，让优化器控制终止条件
        # 只有在达到最大步数时才终止单次episode
        if self.step_count >= self.max_steps:
            self.done = True

        return self.state, reward, self.done

    def _execute_action(self, action: Dict):
        """执行智能体动作（需子类实现）"""
        raise NotImplementedError("子类必须实现_execute_action方法")

    def _calculate_reward(self) -> float:
        """计算奖励值（需子类实现）"""
        raise NotImplementedError("子类必须实现_calculate_reward方法")

    def get_state(self) -> Dict:
        """获取当前环境状态"""
        return self.state

    def is_done(self) -> bool:
        """判断是否结束"""
        return self.done