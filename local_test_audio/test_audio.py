import os
import sys
import glob
import csv
import json

# Adjust Python path to include the BirdNET_Analyzer package
script_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.abspath(os.path.join(script_dir, '..'))
birdnet_pkg_dir = os.path.join(src_dir, 'BirdNET_Analyzer')
sys.path.insert(0, birdnet_pkg_dir)

from birdnet_analyzer.analyze.core import analyze

def main():
    # Path to the example audio file
    input_file = os.path.join(birdnet_pkg_dir, 'birdnet_analyzer', 'example', 'soundscape.wav')
    # Output directory for analysis results
    output_dir = os.path.join(script_dir, 'output')
    os.makedirs(output_dir, exist_ok=True)
    
    # Run analysis, output as CSV
    analyze(input=input_file, output=output_dir, rtype=['csv'], combine_results=False)
    
    # Aggregate counts from CSV
    counts = {}
    for csv_file in glob.glob(os.path.join(output_dir, '*.csv')):
        with open(csv_file, newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                species = row.get('species') or row.get('Species')
                if species:
                    counts[species] = counts.get(species, 0) + 1
    
    # Print the aggregated counts as JSON
    print(json.dumps(counts, indent=2))

if __name__ == '__main__':
    main()
