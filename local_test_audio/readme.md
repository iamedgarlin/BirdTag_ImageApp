py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
cd local_test_audio
pip install librosa resampy tensorflow-cpu==2.15.1 scikit-learn==1.6.1 tqdm soundfile
cd ..
pip install -e src/BirdNET_Analyzer
cd local_test_audio
python test_audio.py