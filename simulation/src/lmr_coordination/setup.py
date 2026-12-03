import os
from glob import glob

from setuptools import setup

paquet = 'lmr_coordination'


def arborescence(dossier):
    """Copie récursive d'un dossier (modèles Gazebo) dans share/."""
    sortie = []
    for racine, _, fichiers in os.walk(dossier):
        if fichiers:
            sortie.append((os.path.join('share', paquet, racine), [os.path.join(racine, f) for f in fichiers]))
    return sortie


setup(
    name=paquet,
    version='0.1.0',
    packages=[paquet],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + paquet]),
        ('share/' + paquet, ['package.xml']),
        ('share/' + paquet + '/launch', glob('launch/*.py')),
        ('share/' + paquet + '/config', glob('config/*.yaml') + glob('config/*.rviz')),
        ('share/' + paquet + '/config/scenarios', glob('config/scenarios/*.yaml')),
        ('share/' + paquet + '/worlds', glob('worlds/*.sdf')),
        ('share/' + paquet + '/dashboard', glob('dashboard/*')),
        ('share/' + paquet + '/cartes', glob('cartes/*.pgm') + glob('cartes/*.yaml')),
    ] + arborescence('models'),
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Nsiri Amine',
    maintainer_email='aminensiri.ing@gmail.com',
    description='Coordination d\'une flotte de robots mobiles latents (LMR) dans une cellule de production',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'agent_robot = lmr_coordination.agent_robot:main',
            'coordinateur = lmr_coordination.coordinateur:main',
            'scenario = lmr_coordination.scenario:main',
            'analyse = lmr_coordination.analyse:main',
            'tableau_bord = lmr_coordination.tableau_bord:main',
            'dashboard = lmr_coordination.dashboard:main',
            'fusion_scans = lmr_coordination.fusion_scans:main',
            'cartographie = lmr_coordination.cartographie:main',
            'essai_navigation = lmr_coordination.essai_navigation:main',
        ],
    },
)
