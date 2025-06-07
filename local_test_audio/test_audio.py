import os
import json
import csv
import sys

# 将项目 src/BirdNET_Analyzer 加入路径，保证能直接导入包
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
birdnet_src = os.path.join(project_root, 'src', 'BirdNET_Analyzer')
sys.path.insert(0, birdnet_src)

import birdnet_analyzer
from birdnet_analyzer.analyze.core import analyze

def main():
    # 定位安装目录下的 example 文件
    pkg_dir = os.path.dirname(birdnet_analyzer.__file__)
    input_file = os.path.join(pkg_dir, 'example', 'soundscape.wav')
    
    # 输出目录
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'output'))
    os.makedirs(output_dir, exist_ok=True)
    
    # 调用分析，强制输出 CSV，不合并
    analyze(
        input=input_file,
        output=output_dir,
        rtype=['csv'],
        combine_results=False
    )
    
    # 聚合 CSV 中的 Common name 计数
    counts = {}
    for fname in os.listdir(output_dir):
        if fname.endswith('.csv'):
            path = os.path.join(output_dir, fname)
            with open(path, newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    species = row['Common name']
                    counts[species] = counts.get(species, 0) + 1
    
    # 打印最终结果
    print(json.dumps(counts, indent=2))

if __name__ == '__main__':
    main()
