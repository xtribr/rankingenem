"""Cria pacote privado de carga. Não conecta ao banco nem aplica a migração."""
import csv
import shutil
import sys
from pathlib import Path

from data.year_resolver import file_sha256
from scripts.skills.prepare_lab import prepare
from scripts.update_enem_year import DEFAULT_REPORT_DIR

HERE = Path(__file__).parent
CANDIDATE = DEFAULT_REPORT_DIR / 'candidata_habilidades_2025'


def package(dest: Path):
    dest.mkdir(mode=0o700, exist_ok=False)
    prepare(dest)
    with (dest / 'ranking.csv').open(encoding='utf-8') as src, (dest / 'expected.csv').open('w', encoding='utf-8') as out:
        writer = csv.writer(out)
        writer.writerow(('codigo_inep', 'participantes'))
        for row in csv.DictReader(src):
            if row['ano'] == '2025':
                writer.writerow((row['codigo_inep'], row['num_participantes']))
    (dest / 'ranking.csv').unlink()
    shutil.copyfile(CANDIDATE / 'school_skills_2025.csv', dest / 'candidate.csv')
    if (file_sha256(dest / 'candidate.csv') != '7068b5ad390374d33850d7fa88449b7ca09b6d13b0bcc7f7b8d7a10e0fde1a2d'
        or file_sha256(CANDIDATE / 'habilidades_2025.csv') != '61446842b2c2d3112b4b81425f2ae2cde925201bc4c39df1cb5cf87eff54321d'):
        raise ValueError('Candidata diferente da ensaiada')
    for name in ('import', 'undo', 'staging', 'promote', 'receipt', 'preflight'):
        shutil.copyfile(HERE / f'{name}.sql', dest / f'{name}.sql')
    checks = ''.join(f'{file_sha256(p)}  {p.name}\n' for p in sorted(dest.iterdir()))
    (dest / 'SHA256SUMS').write_text(checks, encoding='utf-8')


if __name__ == '__main__':
    package(Path(sys.argv[1]))
