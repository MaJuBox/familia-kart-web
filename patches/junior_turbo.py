#!/usr/bin/env python3
"""Turbo secreto do Júnior (pedido da Mayra, 2026-12-12).

Uso: python3 patches/junior_turbo.py <upstream>/src/karts/kart.cpp

Velocidade normal igual à dos outros pilotos da família. Durante
a corrida, apertar a seta para cima (acelerar) 5 vezes num
intervalo curto ativa um turbo só para o kart "junior": +4 m/s de
velocidade máxima e força extra de motor por ~60 s (renovável
repetindo o código). Nada aparece na tela: sem texto, sem ícone,
sem som novo — só o kart anda mais.

Implementação mínima e localizada: injeta a detecção no início de
Kart::updateEnginePowerAndBrakes(int ticks), usando só API pública
existente (getIdent, m_controls.getAccel, increaseMaxSpeed com a
categoria MS_INCREASE_RUBBER, que para jogador humano não é usada
por item nenhum). Estado em variáveis estáticas locais (só existe
um kart "junior"). Falha alto se a âncora mudar no upstream.
"""
import sys

# Assinatura real no commit pinado do port (conferida em 2026-12-12):
# o corpo começa com updateWeight(); antes de updateNitro(ticks); e o
# arquivo usa CRLF — por isso a âncora é montada com a quebra de linha
# detectada no arquivo, preservando o restante byte a byte.
ANCHOR = """void Kart::updateEnginePowerAndBrakes(int ticks)
{
    updateWeight();
    updateNitro(ticks);"""

INJECT = """void Kart::updateEnginePowerAndBrakes(int ticks)
{
    // Familia Kart: turbo secreto do Junior (5x acelerar rapido).
    // Sem nenhum aviso visual, como pedido.
    if (getIdent() == "junior")
    {
        static int fk_presses = 0;
        static int fk_window = 0;
        static bool fk_was_accel = false;
        bool fk_accel = m_controls.getAccel() > 0.5f;
        if (fk_window > 0)
            fk_window -= ticks;
        else
            fk_presses = 0;
        if (fk_accel && !fk_was_accel)
        {
            if (fk_presses == 0)
                fk_window = 240;   // janela p/ as 5 pressoes (ticks)
            if (++fk_presses >= 5)
            {
                fk_presses = 0;
                fk_window = 0;
                increaseMaxSpeed(MaxSpeed::MS_INCREASE_RUBBER,
                                 4.0f, 350.0f, 3600, 120);
            }
        }
        fk_was_accel = fk_accel;
    }
    updateWeight();
    updateNitro(ticks);"""


def main():
    path = sys.argv[1]
    # newline='' preserva CRLF/LF como está no arquivo.
    text = open(path, encoding='utf-8', newline='').read()
    if 'turbo secreto do Junior' in text:
        print('turbo do Júnior já presente, nada a fazer')
        return
    eol = '\r\n' if '\r\n' in text else '\n'
    anchor = ANCHOR.replace('\n', eol)
    inject = INJECT.replace('\n', eol)
    if text.count(anchor) != 1:
        sys.exit('âncora de updateEnginePowerAndBrakes não encontrada '
                 f'ou ambígua: {text.count(anchor)} ocorrência(s)')
    if '#include "karts/max_speed.hpp"' not in text:
        sys.exit('kart.cpp sem include de max_speed.hpp; revisar patch')
    text = text.replace(anchor, inject)
    open(path, 'w', encoding='utf-8', newline='').write(text)
    print('turbo secreto do Júnior injetado em', path)


if __name__ == '__main__':
    main()
