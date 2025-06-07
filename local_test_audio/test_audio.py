import os
import json
import csv
import sys

# Add the project src/BirdNET_Analyzer to the path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
birdnet_src = os.path.join(project_root, 'src', 'BirdNET_Analyzer')
sys.path.insert(0, birdnet_src)

import birdnet_analyzer
from birdnet_analyzer.analyze.core import analyze

def main():
    # Input sample file
    pkg_dir = os.path.dirname(birdnet_analyzer.__file__)
    input_file = os.path.join(pkg_dir, 'example', 'soundscape.wav')
    
    # Output Directory
    output_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), 'output'))
    os.makedirs(output_dir, exist_ok=True)
    
    # Perform analysis: Output CSV only, no merging
    analyze(
        input=input_file,
        output=output_dir,
        rtype=['csv'],
        combine_results=False
    )
    
    # Aggregate all files ending with .BirdNET.results.csv
    counts = {}
    for fname in os.listdir(output_dir):
        if not fname.endswith('.BirdNET.results.csv'):
            continue
        path = os.path.join(output_dir, fname)
        with open(path, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            # Find the "common name" column
            header_keys = reader.fieldnames or []
            common_key = next((k for k in header_keys if 'common' in k.lower()), None)
            if common_key is None:
                print(f"Unable to find Common name column in {fname}, field list: {header_keys}")
                continue
            for row in reader:
                species = row.get(common_key, '').strip()
                if species:
                    counts[species] = counts.get(species, 0) + 1
    
    print(json.dumps(counts, indent=2, ensure_ascii=False))

if __name__ == '__main__':
    main()
