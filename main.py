# -*- coding: utf-8 -*-
# ACE抑制酶配体智能优化系统
# 主程序入口
# 工程师: 杜杨洋, 文重

import numpy as np
import os
from environment.ace_environment import ACEEnvironment
from decision.agent import ACAgent
from optimization.closed_loop_optimizer import ClosedLoopOptimizer
from interfaces.pdb_database_interface import fetch_ace_structure

def get_high_quality_ace_structure():
    """获取高质量的ACE结构，避免1O8A的Lewis结构问题"""
    ace_candidates = [
        "4APH",  # 2.0 Å分辨率，ACE与抑制剂复合物，Lewis结构清晰
        "1O86",  # 2.0 Å分辨率，ACE C端结构域，结构优化良好
        "3BKK",  # 1.9 Å分辨率，ACE与Lisinopril复合物
        "4BZR",  # 2.1 Å分辨率，ACE双结构域，现代结构
        "1UZE",  # 2.0 Å分辨率，ACE与Enalaprilat复合物
        "2C6F",  # 1.8 Å分辨率，ACE与抑制剂复合物
    ]
    
    for pdb_id in ace_candidates:
        try:
            print(f"尝试获取高质量ACE结构: {pdb_id}")
            structure = fetch_ace_structure(pdb_id)
            if structure:
                print(f"✓ 成功获取ACE结构: {pdb_id}")
                return structure, pdb_id
        except Exception as e:
            print(f"获取{pdb_id}失败: {e}")
            continue
    
    raise Exception("所有高质量ACE结构均无法获取，无法继续")

def main():
    """ACE抑制酶配体智能优化系统主入口"""
    # 设置随机种子，确保结果可复现
    np.random.seed(42)

    # 创建输出目录
    for dir_name in ['results', 'figures', 'logs']:
        os.makedirs(dir_name, exist_ok=True)

    # 1. 准备初始肽段库（示例序列）
    initial_peptide_library = [
        "ACEPFR", "LKPAPR", "APKPPR", "SPWQPP", "QEPVPP",
        "GAPSLP", "PAPRPP", "LEPFRV", "DAPRGF", "KPPRGP",
        "SPFAPP", "QPPRPF", "AAPLPR", "PVPFRP", "EAPRGP"
    ]
    print(f"初始肽段库大小: {len(initial_peptide_library)}")

    """# 2. 创建ACE环境
    try:
        ace_environment = ACEEnvironment(
            peptide_library=initial_peptide_library,
            ace_pdb_id="1O8A"
        )
        print(f"成功加载ACE酶结构 (PDB ID: 1O8A)")
    except Exception as e:
        print(f"ACE环境初始化失败: {e}")
        return"""
    
     # 2. 创建ACE环境 - 修改这部分
    try:
        # 获取高质量ACE结构
        ace_structure, pdb_id = get_high_quality_ace_structure()
        
        ace_environment = ACEEnvironment(
            peptide_library=initial_peptide_library,
            ace_structure=ace_structure,  # 直接传入结构
            ace_pdb_id=pdb_id  # 传入实际使用的PDB ID
        )
        print(f"成功加载ACE酶结构 (PDB ID: {pdb_id})")
    except Exception as e:
        print(f"ACE环境初始化失败: {e}")
        return

    # 3. 创建智能体
    state_dim = 5  # 简化的状态维度
    action_dim = 3  # 三种动作类型
    agent = ACAgent(
        state_dim=state_dim,
        action_dim=action_dim,
        epsilon=0.9,
        epsilon_decay=0.99,
        epsilon_min=0.1,
        alpha=0.1,
        gamma=0.95
    )
    print("智能体初始化完成")

    # 4. 创建闭环优化器
    optimizer = ClosedLoopOptimizer(
        environment=ace_environment,
        agent=agent,
        max_iterations=30,
        improvement_threshold=0.02,  # 降低改进阈值，使其更容易满足
        patience=10  # 增加容忍度，允许更多次无改进的迭代
    )
    print("闭环优化器初始化完成")

    # 5. 运行优化流程
    print("\n===== 启动配体优化流程 =====")
    optimization_result = optimizer.run_optimization()

    # 6. 保存和展示优化结果
    if optimization_result['success']:
        best_ligand = optimization_result['best_ligand']
        print("\n===== 优化结果摘要 =====")
        print(f"最佳配体序列: {best_ligand['sequence']}")
        print(f"预测活性分数: {best_ligand['activity_score']:.4f}")
        if best_ligand.get('glide_score') is not None:
            print(f"Glide对接分数: {best_ligand['glide_score']:.4f}")
        
        # 保存详细结果到文件
        optimizer.save_results('results/optimization_summary.json')
        print("\n详细优化历史和结果已保存至 results/optimization_summary.json")

        # 打印Top 5配体
        print("\n--- Top 5 候选配体 ---")
        for i, ligand in enumerate(optimization_result['top_5_ligands'], 1):
            print(f"{i}. 序列: {ligand['sequence']}, 活性: {ligand['activity_score']:.4f}")
    else:
        print("优化流程未找到有效配体")

    print("\n===== 配体优化流程完成 =====")

if __name__ == "__main__":
    import time
    start_time = time.time()
    main()
    end_time = time.time()
    print(f"总运行时间: {end_time - start_time:.2f}秒")