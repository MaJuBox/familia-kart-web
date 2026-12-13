#!/usr/bin/env python3
"""Habilidades dos karts da Família (pedido da Mayra, 2026-12-12).

Uso: python3 patches/kart_stats.py <upstream>/data/kart_characteristics.xml

Insere dois tipos de kart novos em <kart-types> (valores relativos
à base do jogo: power 950, max-speed 25 m/s, mass 350 kg):

- "familia" (Lunna, Mayra, Thaylanna, Thaynna): forte e igual para
  as quatro — power *1.0 (950, vs 831 do medium), max-speed *1.04
  (26 m/s), mass *0.72 (252 kg), nitro engine-force *0.9 e
  consumption *1.1, curva do medium.
- Júnior: velocidade NORMAL igual às outras. O turbo dele é
  secreto e temporário (5x seta para cima na corrida), via
  patches/junior_turbo.py — não é estatística permanente.

Os kart.xml gerados por tools/build_pilotos3d.py usam
type="familia". Falha alto se a âncora sumir.
"""
import sys

FAMILIA = '''        <characteristic name="familia">
            <turn radius="0:2.3 10:8.625 25:17.25 45:34.5" />
            <engine power="*1.0" max-speed="*1.04" brake-factor="*0.9"
                    max-speed-reverse-ratio="*0.75" />
            <gear switch-ratio="0.1 0.25 0.45 0.7 1 4"
                  power-increase="2.4 2 1.7 1.4 1.2 1" />
            <mass value="*0.72" />
            <startup boost="*0.9 *0.9" />
            <explosion time="*0.8" radius="*0.8" />
            <nitro engine-force="*0.9" consumption="*1.1"
                   max-speed-increase="*1.1" />
            <slipstream duration-factor="*0.8" fade-out-time="*1" />
        </characteristic>


    </kart-types>'''


def main():
    path = sys.argv[1]
    text = open(path, encoding='utf-8').read()
    if 'name="familia"' in text:
        print('tipos familia já presentes, nada a fazer')
        return
    if text.count('</kart-types>') != 1:
        sys.exit('âncora </kart-types> não encontrada ou ambígua')
    text = text.replace('</kart-types>', FAMILIA)
    open(path, 'w', encoding='utf-8').write(text)
    print('tipo familia inserido em', path)


if __name__ == '__main__':
    main()
