import sys
import os
import yaml

def main():
    yaml_path = os.path.join(os.path.dirname(__file__), "OpenBioMed-main", "configs", "workflow", "directed_evolution.yaml")
    if not os.path.exists(yaml_path):
        print(f"YAML 文件未找到: {yaml_path}")
        return
    with open(yaml_path, "r", encoding="utf-8") as f:
        workflow_config = yaml.safe_load(f)
    print("成功加载工作流配置：")
    print(workflow_config)

if __name__ == "__main__":
    main()