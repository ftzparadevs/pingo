# Pingo

Widget de voz em *liquid glass* para o ditado do [OpenWhispr](https://github.com/OpenWhispr/openwhispr).
Aperte **F9**, ouça a gota cair e veja sua voz no equalizador.

![Estados do Pingo: parado, ouvindo, processando e concluído](docs/estados.png)

| Estado | O que acontece |
|---|---|
| Parado | cápsula pequena de vidro no rodapé da tela |
| Ouvindo | a cápsula se abre e equaliza a sua voz |
| Processando | vira uma gota líquida |
| Concluído | mostra um check e volta ao repouso |

O Pingo apenas acompanha o OpenWhispr pelo D-Bus: quem ouve o atalho, transcreve e cola o texto continua sendo ele.
Enquanto o Pingo está aberto, o indicador do OpenWhispr fica invisível; ao fechar, ele volta.

## Requisitos

- Linux com sessão **X11** (testado no Ubuntu 24.04 com GNOME). Wayland não é suportado.
- [OpenWhispr](https://github.com/OpenWhispr/openwhispr) (testado na versão 1.12.8)
- Pacotes do sistema:

```bash
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 \
                 alsa-utils pipewire-bin xdotool x11-utils
```

## Instalação

```bash
git clone https://github.com/ftzparadevs/pingo.git
cd pingo
./install.sh
```

Para desinstalar: `./install.sh --remove`. Se mover a pasta, rode `./install.sh` de novo.

## Ajustes

| O quê | Onde (`pingo.py`) |
|---|---|
| Tamanho | `scale` |
| Sons | chamadas de `drop(...)` |
| Sensibilidade do microfone | o piso `0.025` e o ganho `11` em `listen_levels` |

O áudio capturado para o equalizador é processado em memória e não é salvo.

## Desenvolvimento

```bash
python3 pingo.py --test        # confere estados e equalizador
python3 pingo.py --demo /tmp   # salva um PNG de cada estado
```

## Licença

[MIT](LICENSE)
