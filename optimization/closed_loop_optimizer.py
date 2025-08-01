# -*- coding: utf-8 -*-
# 闭环优化模块
# 工程师: 杜杨洋, 文重

import numpy as np
import json
import matplotlib.pyplot as plt
from typing import Dict, List, Optional, Tuple
from environment.ace_environment import ACEEnvironment
from decision.agent import ACAgent
from interfaces.openbiomed_interface import generate_peptide_variants

class ClosedLoopOptimizer:
    """ACE抑制酶配体闭环优化器，实现数据驱动的配体设计优化流程"""
    def __init__(
            self,
            environment: ACEEnvironment,
            agent: ACAgent,
            max_iterations: int = 50,
            improvement_threshold: float = 0.1,
            patience: int = 5
    ):
        """初始化闭环优化器
        Args:
            environment: ACE环境实例
            agent: 智能体实例
            max_iterations: 最大优化迭代次数
            improvement_threshold: 改进阈值，低于此值视为无显著改进
            patience: 容忍无改进的迭代次数
        """
        self.environment = environment
        self.agent = agent
        self.max_iterations = max_iterations
        self.improvement_threshold = improvement_threshold
        self.patience = patience

        # 优化历史记录
        self.optimization_history = {
            'iteration': [],
            'best_activity_score': [],
            'best_glide_score': [],
            'average_reward': [],
            'epsilon': []
        }

        # 最佳配体记录
        self.best_ligands = []
        self.current_best_score = -np.inf
        self.current_best_ligand = None
        self.no_improvement_count = 0

    def run_optimization(self, initial_library: Optional[List[str]] = None) -> Dict:
        """运行完整的闭环优化流程
        Args:
            initial_library: 初始肽段库，若为None则使用环境中的肽段库
        Returns:
            优化结果摘要
        """
        print("开始配体闭环优化流程...")
        print(f"最大迭代次数: {self.max_iterations}")
        print(f"改进阈值: {self.improvement_threshold}")

        # 重置环境和智能体
        state = self.environment.reset()
        if initial_library and hasattr(self.environment, 'peptide_library'):
            self.environment.peptide_library = initial_library
            # 重新重置以使用新的肽段库
            state = self.environment.reset()
        
        # 初始化最佳配体信息
        if state.get('current_ligand_sequence') and state.get('activity_score', 0) > self.current_best_score:
            self.current_best_score = state['activity_score']
            self.current_best_ligand = state['current_ligand_sequence']
            self.best_ligands.append({
                'iteration': 0,
                'sequence': self.current_best_ligand,
                'activity_score': self.current_best_score,
                'glide_score': state.get('glide_score'),
                'ic50_value': state.get('ic50_value')
            })
            print(f"初始配体: {self.current_best_ligand}, 活性分数: {self.current_best_score:.4f}")

        # 存储每次迭代的奖励
        iteration_rewards = []

        for iteration in range(1, self.max_iterations + 1):
            print(f"\n=== 迭代 {iteration}/{self.max_iterations} ===")
            total_reward = 0
            done = False
            episode_states = []
            episode_actions = []
            episode_rewards = []

            # 记录迭代开始时的最佳分数
            iteration_start_score = self.current_best_score
            iteration_found_improvement = False
            
            # 单轮优化循环 - 每次迭代执行多个动作
            actions_per_iteration = 5  # 每次迭代执行5个动作
            for action_step in range(actions_per_iteration):
                if done:
                    break
                    
                # 智能体选择动作
                action, action_idx = self.agent.choose_action(state)
                episode_states.append(state.copy())
                episode_actions.append((action, action_idx))

                # 执行动作并获取反馈
                next_state, reward, done = self.environment.step(action)
                total_reward += reward
                episode_rewards.append(reward)

                # 智能体学习
                self.agent.learn(state, action, reward, next_state, action_idx)
                state = next_state

                # 记录最佳配体
                if state['activity_score'] > self.current_best_score:
                    improvement = state['activity_score'] - self.current_best_score
                    self.current_best_score = state['activity_score']
                    self.current_best_ligand = state['current_ligand_sequence']
                    self.best_ligands.append({
                        'iteration': iteration,
                        'sequence': self.current_best_ligand,
                        'activity_score': self.current_best_score,
                        'glide_score': state.get('glide_score'),
                        'ic50_value': state.get('ic50_value')
                    })
                    print(f"发现更好的配体! 活性分数: {self.current_best_score:.4f}, 序列: {self.current_best_ligand}")
                    print(f"改进: {improvement:.4f}")
                    
                    # 检查改进是否显著
                    if improvement >= self.improvement_threshold:
                        iteration_found_improvement = True
            
            # 在迭代结束后检查是否有显著改进
            if iteration_found_improvement:
                self.no_improvement_count = 0
            else:
                self.no_improvement_count += 1
                
            # 检查是否需要提前终止（在迭代结束后）
            if self.no_improvement_count >= self.patience:
                print(f"连续{self.patience}次迭代无显著改进，提前终止优化")
                break

            # 记录迭代结果
            iteration_rewards.append(total_reward)
            self.optimization_history['iteration'].append(iteration)
            self.optimization_history['best_activity_score'].append(self.current_best_score)
            self.optimization_history['best_glide_score'].append(state.get('glide_score', np.nan))
            self.optimization_history['average_reward'].append(np.mean(episode_rewards) if episode_rewards else 0)
            self.optimization_history['epsilon'].append(self.agent.epsilon)

            print(f"迭代 {iteration} 完成. 总奖励: {total_reward:.2f}, 当前最佳活性分数: {self.current_best_score:.4f}")
            print(f"当前探索率: {self.agent.epsilon:.4f}, 无改进次数: {self.no_improvement_count}")

            # 如果找到足够好的配体，提前结束
            if self.current_best_score > 0.95:
                print("找到优质配体，提前结束优化流程")
                break

        # 完成优化，生成结果摘要
        print("\n=== 优化流程完成 ===")
        optimization_result = self._generate_result_summary()

        # 可视化优化过程
        self._visualize_optimization_history()

        return optimization_result

    def _generate_result_summary(self) -> Dict:
        """生成优化结果摘要"""
        if not self.best_ligands:
            # 如果没有记录最佳配体，但有当前配体信息，则使用当前配体
            if self.current_best_ligand and self.current_best_score > -np.inf:
                best_ligand_info = {
                    'iteration': 0,
                    'sequence': self.current_best_ligand,
                    'activity_score': self.current_best_score,
                    'glide_score': None,
                    'ic50_value': None
                }
                return {
                    'success': True,
                    'message': '优化完成，使用初始配体作为最佳结果',
                    'best_ligand': best_ligand_info,
                    'best_activity_score': self.current_best_score,
                    'top_5_ligands': [best_ligand_info],
                    'total_iterations': len(self.optimization_history['iteration']),
                    'improvement_rate': 0.0,
                    'optimization_history': self.optimization_history
                }
            else:
                return {
                    'success': False,
                    'message': '未找到有效配体',
                    'best_ligand': None,
                    'best_activity_score': 0,
                    'optimization_history': self.optimization_history
                }

        # 按活性分数排序最佳配体
        sorted_best = sorted(self.best_ligands, key=lambda x: x['activity_score'], reverse=True)
        top_5_ligands = sorted_best[:5]

        return {
            'success': True,
            'message': f'优化完成，共迭代{len(self.optimization_history["iteration"])}次',
            'best_ligand': sorted_best[0],
            'best_activity_score': sorted_best[0]['activity_score'],
            'top_5_ligands': top_5_ligands,
            'total_iterations': len(self.optimization_history['iteration']),
            'improvement_rate': self._calculate_improvement_rate(),
            'optimization_history': self.optimization_history
        }

    def _calculate_improvement_rate(self) -> float:
        """计算平均改进率"""
        if len(self.best_ligands) < 2:
            return 0.0

        total_improvement = 0.0
        for i in range(1, len(self.best_ligands)):
            improvement = self.best_ligands[i]['activity_score'] - self.best_ligands[i-1]['activity_score']
            if improvement > 0:
                total_improvement += improvement

        return total_improvement / (len(self.best_ligands) - 1) if len(self.best_ligands) > 1 else 0

    def save_results(self, file_path: str):
        """将优化结果保存到文件"""
        results_to_save = {
            'summary': self._generate_result_summary(),
            'optimization_history': self.optimization_history,
            'best_ligands_history': self.best_ligands
        }
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(results_to_save, f, ensure_ascii=False, indent=4)

    def _visualize_optimization_history(self) -> None:
        """可视化优化历史记录"""
        try:
            # 创建图形目录
            import os
            if not os.path.exists('figures'):
                os.makedirs('figures')

            # 创建多子图可视化
            fig, axes = plt.subplots(2, 2, figsize=(15, 12))
            fig.suptitle('ACE抑制酶配体优化过程', fontsize=16)

            # 活性分数趋势
            axes[0, 0].plot(
                self.optimization_history['iteration'],
                self.optimization_history['best_activity_score'],
                'b-', marker='o'
            )
            axes[0, 0].set_title('最佳活性分数趋势')
            axes[0, 0].set_xlabel('迭代次数')
            axes[0, 0].set_ylabel('活性分数')
            axes[0, 0].grid(True)

            # Glide分数趋势
            axes[0, 1].plot(
                self.optimization_history['iteration'],
                self.optimization_history['best_glide_score'],
                'g-', marker='s'
            )
            axes[0, 1].set_title('最佳Glide对接分数趋势')
            axes[0, 1].set_xlabel('迭代次数')
            axes[0, 1].set_ylabel('Glide分数 (越低越好)')
            axes[0, 1].grid(True)

            # 平均奖励趋势
            axes[1, 0].plot(
                self.optimization_history['iteration'],
                self.optimization_history['average_reward'],
                'r-', marker='^'
            )
            axes[1, 0].set_title('平均奖励趋势')
            axes[1, 0].set_xlabel('迭代次数')
            axes[1, 0].set_ylabel('平均奖励')
            axes[1, 0].grid(True)

            # 探索率衰减
            axes[1, 1].plot(
                self.optimization_history['iteration'],
                self.optimization_history['epsilon'],
                'purple', marker='d'
            )
            axes[1, 1].set_title('探索率衰减')
            axes[1, 1].set_xlabel('迭代次数')
            axes[1, 1].set_ylabel('探索率 (ε)')
            axes[1, 1].grid(True)

            # 调整布局并保存
            plt.tight_layout(rect=[0, 0, 1, 0.96])  # 为标题留出空间
            plt.savefig('figures/optimization_history.png', dpi=300)
            plt.close()
            print("优化历史可视化已保存至figures/optimization_history.png")

        except Exception as e:
            print(f"可视化生成失败: {e}")

    def generate_new_library(self, size: int = 20) -> List[str]:
        """基于当前最佳配体生成新的肽段库
        Args:
            size: 新库大小
        Returns:
            新肽段库
        """
        if not self.best_ligands:
            print("尚无最佳配体，无法生成新肽段库")
            return []

        # 获取前5个最佳配体
        sorted_best = sorted(self.best_ligands, key=lambda x: x['activity_score'], reverse=True)
        parent_ligands = [ligand['sequence'] for ligand in sorted_best[:5]]

        new_library = []

        # 为每个父配体生成变体
        for parent in parent_ligands:
            # 生成变体，突变率随迭代增加而降低
            mutation_rate = max(0.05, 0.3 - (len(self.optimization_history['iteration']) / self.max_iterations) * 0.25)
            variants = generate_peptide_variants(
                parent_sequence=parent,
                num_variants=size // len(parent_ligands),
                mutation_rate=mutation_rate,
                strategy='directed'
            )
            new_library.extend(variants)

        # 去重并确保库大小
        new_library = list(set(new_library))  # 去重
        if len(new_library) < size:
            # 如果不足，从原始库中补充
            original_lib = getattr(self.environment, 'peptide_library', [])
            if original_lib:
                additional = min(size - len(new_library), len(original_lib))
                new_library.extend(random.sample(original_lib, additional))

        print(f"生成新肽段库，大小: {len(new_library)}, 平均突变率: {mutation_rate:.3f}")
        return new_library[:size]  # 确保不超过指定大小