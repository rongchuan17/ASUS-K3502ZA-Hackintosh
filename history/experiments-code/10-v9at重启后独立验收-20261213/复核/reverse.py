from pathlib import Path
s=(Path(__file__).parent/'paired.py').read_text()
s=s.replace('[0,1,1,0,0,1]','[1,0,0,1,1,0]').replace('i,mode in enumerate([1,0,0,1,1,0])','i,mode in enumerate([0,1,1,0,0,1])').replace("f'long","f'reverse").replace("'long.json'","'reverse.json'").replace("'fixed.json'","'fixed2.json'").replace("'env.txt'","'env2.txt'")
exec(s)
