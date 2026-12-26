<h1 align="center"><img src="docs/imagenes/cabecera.svg" alt="ManAgents" width="100%"></h1>

<p align="center"><strong>Todos os seus projetos e seus agentes de programação, em uma tela</strong></p>

<p align="center">
  <a href="README.md"><img src="docs/imagenes/idiomas/en.svg" alt="English" height="32"></a>
  <a href="README.es.md"><img src="docs/imagenes/idiomas/es.svg" alt="Español" height="32"></a>
  <a href="README.fr.md"><img src="docs/imagenes/idiomas/fr.svg" alt="Français" height="32"></a>
  <a href="README.de.md"><img src="docs/imagenes/idiomas/de.svg" alt="Deutsch" height="32"></a>
  <a href="README.pt.md"><img src="docs/imagenes/idiomas/pt-actual.svg" alt="Português" height="32"></a>
</p>

Aplicativo de desktop para Linux que serve para tocar vários projetos com agentes de programação no terminal,
como [Claude Code](https://claude.com/claude-code) e [OpenCode](https://opencode.ai). Reúne em uma tela do que
trata cada projeto, suas tarefas, suas sessões, seus serviços e os **agentes autônomos** que trabalham nele.
Está em inglês e em espanhol; este guia cita os botões em inglês.

[Instalar](#instalação) · [Experimentar com projetos inventados](#primeiros-passos) · [Usar no navegador](#painel-web)

![A cabine: projetos, sessões conforme o contexto, tarefas e serviços](docs/imagenes/en/cabina.webp)

*A cabine. Cada planeta é uma sessão: quanto mais longe da estrela, mais contexto ela carrega.
Depois de um `/clear`, continua sendo o mesmo planeta.*

## Por quê

Uma sessão longa com um agente custa caro: em um projeto grande, pode passar de 500.000 tokens de contexto, e
retomá-la envia todos de novo. O ManAgents propõe sessões curtas que não começam do zero:

1. **Você abre uma sessão** pelo aplicativo e ela começa com um resumo curto do projeto: o que é, as tarefas
   abertas e por onde continuar.
2. **Você trabalha** nela sem sair do aplicativo, vendo quanto contexto ela carrega.
3. **Você a encerra** com `/bitacora`, que anota o que foi feito e o próximo passo.
4. **Em outro dia você abre uma nova**, em vez de carregar toda a conversa anterior.

O estado de cada projeto fica no **cofre** (*vault*), uma pasta de notas em Markdown que você pode abrir e
editar com o Obsidian. As notas são suas e podem ser lidas sem o ManAgents.

## O que ele faz

- **Projetos e tarefas.** Mostra a ficha, as tarefas e o diário de cada projeto, e por onde continuar. As
  caixas são marcadas pelo aplicativo.
- **Projetos novos.** “+” cria a pasta com git e suas notas. Se você quiser, o Claude faz perguntas e
  preenche a ficha e as primeiras tarefas. “Delete project…” manda a pasta e as notas para a lixeira do sistema.
- **Sessões.** Lista as que você já tem, com contexto e custo, e avisa sobre as pesadas demais. Abre e retoma
  sessões em uma aba do aplicativo ou no seu terminal.
- **Ao vivo.** Ao lado da sessão, mostra o contexto, os arquivos e as skills que ela está usando.
- **Agentes autônomos.** Você passa uma tarefa e eles trabalham sozinhos, com limites e um relatório do que
  fizeram.
- **Regras que são cumpridas.** O que um programa consegue verificar é sempre recusado do mesmo jeito, em vez de
  ficar em uma instrução que o agente pode ignorar.
- **Serviços.** Inicia, para e mostra o log do que o projeto precisa: docker compose, ou processos como um
  backend ou um frontend.
- **Custo e cota.** Guarda o que foi gasto por projeto, mesmo que você apague as conversas, e mostra quanto da
  sua cota já foi usado.

![Uma sessão dentro do aplicativo, com os arquivos e as skills que ela usa ao vivo](docs/imagenes/en/sesion.webp)

*Uma sessão no aplicativo. À direita, o contexto, as skills e os arquivos conforme ela mexe neles.*

O aplicativo inicia o ManAgents sozinho. Fechar a janela deixa as sessões abertas, e elas continuam lá quando você o abre de
novo; “Quit” as encerra. É escrito em Rust com GTK 4 e tem seu próprio terminal (VTE), então não precisa de navegador.

### As notas do projeto

![O diário, a ficha e as tarefas de um projeto, a busca e o arquivamento das tarefas concluídas](docs/imagenes/en/notas.webp)

*O diário, a ficha e as tarefas vêm do cofre. A busca filtra tarefas e sessões, e o que você marca fica salvo
nas suas notas.*

### Os serviços

![Iniciar o site de um projeto, ver seu log e pará-lo](docs/imagenes/en/servicios.webp)

*Iniciar o site de um projeto, ver seu log ao vivo e pará-lo.*

### Painel web

O mesmo trabalho pode ser feito no navegador, por exemplo onde o aplicativo não puder ser instalado. O comando `managents`
inicia o painel e o abre; Ctrl+C o encerra:

```bash
managents                 # inicia em uma porta livre e abre o navegador
managents --no-open       # só imprime o link
managents --port 8800     # em uma porta fixa
```

![Duas sessões de projetos diferentes abertas em abas, com as tarefas de cada uma](docs/imagenes/en/varias-sesiones.webp)

*Uma aba por sessão, de qualquer projeto. Enquanto uma trabalha, você pode voltar à cabine ou abrir outra, e
manter ao lado as tarefas do projeto.*

O aplicativo e o painel são duas faces do mesmo servidor. Para usar os dois ao mesmo tempo, inicie antes o `managents`: o
aplicativo se conecta a ele e os dois mostram as mesmas sessões. [O que muda entre eles](escritorio/PARIDAD.md) (em espanhol)
está sempre atualizado.

As imagens foram gravadas na demonstração (`managents-escritorio --demo`): os projetos são inventados e os modelos,
simulados.

O ManAgents só escuta no seu computador (`127.0.0.1`) e não chama nenhum modelo: navegar por ele não gasta
tokens. As sessões e os agentes que você abre, sim.

## Agentes autônomos

Um agente autônomo pega uma tarefa e trabalha nela sem você estar presente.

![Lançar um agente em uma tarefa, acompanhar seu log, ler seu relatório e guardá-lo](docs/imagenes/en/agente.webp)

*Lançar um agente, acompanhar seu log, ler o relatório e guardá-lo. O modelo é simulado; o relatório é escrito
pelo ManAgents.*

Para usar um:

1. **Marque a tarefa** com `#auto` em `Tareas.md`. Funcionam bem as pequenas e fechadas, que possam ser
   verificadas e não precisem de uma decisão sua:

   ```markdown
   - [ ] Adicionar um teste para as datas vazias do importador #auto
   ```

2. **Clique em “Launch agent”** nessa tarefa e escolha o modelo.
3. **Leia o relatório** quando ele terminar. A tarefa terá passado de `#auto` para `#revisar`.
4. **Revise a branch dele** e faça o merge você mesmo, se ela convencer você.

Com o Claude Code, abra antes `claude` uma vez na pasta do projeto e outra na do cofre, e aceite o aviso de
confiança: sem isso, ele se recusa a lançar o agente.

Cada agente trabalha dentro destes limites:

- Tem seu próprio *worktree* do git e sua branch, e não mexe na sua cópia de trabalho.
- Tem instruções para não fazer `git push`, nem merge, nem abrir um PR.
- Para ao atingir seu limite de tempo, 30 minutos por padrão, mesmo que você feche o ManAgents.
- Se faltar uma decisão, deixa a pergunta no diário e termina.

O **relatório** não é o que o agente conta, mas o que o ManAgents verifica na sessão dele e no git: comandos
executados e quais falharam, commits, arquivos, duração e custo. Cada afirmação do agente aparece marcada
conforme sua prova tenha sido encontrada ou não. “Keep” o guarda no cofre.

Esses limites evitam descuidos, mas não são um ambiente isolado: o agente executa comandos no seu computador
com o seu usuário. Com o OpenCode, o systemd também deixa somente para leitura o disco de que ele não precisa.

## Regras que são cumpridas

Uma skill é texto: o agente a lê e decide se vai segui-la. O ManAgents pode transformar em regras as instruções
que um programa sabe verificar. Elas são ativadas projeto a projeto e nenhum modelo participa: a mesma ação
recebe sempre a mesma resposta.

| Controle | O que recusa | Quando |
|---|---|---|
| Leitura obrigatória | Editar um tipo de arquivo sem ter carregado sua skill | Antes de editar |
| Comandos e conteúdo | Um comando ou uma linha que descumpre uma regra | Antes de executar ou escrever |
| Git | Um commit que adiciona uma linha que descumpre uma regra, mesmo com `--no-verify` | Quando a branch se move |

Os dois primeiros são hooks do Claude Code e valem também para seus subagentes e para o agente autônomo. O do git
vale para qualquer ferramenta, inclusive o OpenCode, e convive com os hooks que o repositório já tenha. O agente
recebe o motivo, para poder se corrigir sozinho. Se um controle falha, a ação é bloqueada.

As regras ficam no cofre, em `Agente/Skills/<skill>/reglas.json`, ao lado de cada `SKILL.md`. As chaves estão em
espanhol:

```json
{
  "lectura": ["*.sql"],
  "reglas": [
    {
      "id": "merge-com-commit",
      "tipo": "orden",
      "patron": "^gh pr merge(?!.*--match-head-commit)",
      "motivo": "Passe --match-head-commit com o commit que passou na CI.",
      "salta": ["gh pr merge 31 --squash"],
      "no_salta": ["gh pr merge 31 --match-head-commit c3f41cd"]
    }
  ]
}
```

`lectura` (leitura) diz quais arquivos exigem essa skill, que também precisa estar em `~/.claude/skills/`. Cada
regra tem um caso que deve ser recusado (`salta`) e outro que não (`no_salta`): se ela não os cumprir, nada é
ativado. `tipo` é `orden` (um comando) ou `contenido` (linhas adicionadas, nos arquivos indicados em `ficheros`).

```bash
managents reglas activar MeuProjeto          # coloca os controles
managents reglas estado MeuProjeto           # os que estão ativos de verdade
managents reglas permitir merge-com-commit   # uma exceção, para uma única vez
managents reglas apagar merge-com-commit     # deixa de aplicá-la no projeto desta pasta; `encender` volta a ligá-la
managents reglas desactivar MeuProjeto
```

“Rules…”, no fim do cartão do projeto, mostra esse mesmo estado e também os ativa. Lista
ainda cada regra com o que faz, quando dispara e os seus exemplos, e liga as que estão desligadas. Desligá-las só se faz
no terminal.

**Fazer merge só com os testes aprovados.** Se o GitHub protege a branch principal, quem exige os testes é o servidor.
Se o repositório é privado e o plano não permite protegê-la, `activar` coloca uma barreira local: nada é enviado
diretamente para a branch principal, e `gh pr merge` só passa se os testes desse commit exato foram aprovados. Você diz
quais valem, um workflow do GitHub Actions ou comandos executados na sua máquina:

```bash
managents reglas pruebas MeuProjeto --ci CI --orden "npm test"
managents reglas probar                       # executa os comandos e registra o commit
```

As exceções são dadas por você, no seu terminal; ao agente esse comando é recusado. É preciso ter o Claude Code
2.1.295 ou posterior e um git que aceite hooks na configuração (testado com o 2.56). Nada disso vai para o
repositório do projeto.

**O que isso não garante.** Um padrão vê a forma, não a intenção: o mesmo erro escrito de outro jeito passa. E o
agente trabalha com o seu usuário, então são vigiados os caminhos conhecidos para desligar os controles, não todos
os possíveis. O que não pode falhar, exija também no servidor, com a CI e a proteção de branch.

## Compatibilidade

### Ferramentas de agentes

| | Claude Code | OpenCode | Codex |
|---|---|---|---|
| Abrir e retomar sessões | Sim | Sim | Não |
| Lista com contexto e custo | Sim | Sim | Não |
| Ao vivo | Contexto, arquivos e skills | Contexto e arquivos | Não |
| Agentes autônomos | Sim, escolhendo o modelo | Sim, com o modelo configurado | Não |
| Cota | 5 horas e semanal (Pro ou Max) | Uso das últimas 5 horas | 5 horas e semanal ¹ |
| Registro de custos | Sim | Sim | Só tokens ¹ |
| Última versão testada | 2.1.354 | 1.19.6 | Nenhuma com conta |

¹ Lido dos logs locais do Codex. O formato não foi verificado com uma conta real.

O OpenCode é detectado ao iniciar e precisa de um modelo definido na sua configuração. O ManAgents depende de
opções e formatos que essas ferramentas mudam com frequência: com outra versão, algo pode deixar de funcionar.

### Sistema e programas

| Programa | É necessário? | Para quê |
|---|---|---|
| Linux | Sim | Não testado no macOS nem no Windows (nem com WSL) |
| Python 3.11 ou posterior | Sim | Testado de 3.11 a 3.14 |
| GTK 4.14, libadwaita 1.5 e VTE 0.76, ou posteriores | Para o aplicativo | O Ubuntu 24.04 e o Arch já os têm. Para compilá-lo, também Rust 1.92 |
| Um navegador | Para o painel web | Testado no Chrome e no Firefox. A cena 3D usa WebGL; sem ele, o resto funciona |
| Claude Code ou OpenCode | Para as sessões | “Create overview” e “Define it with Claude” usam sempre o Claude Code |
| git | Para os agentes | Seus worktrees e branches; `/bitacora` também o usa |
| systemd de usuário | Para agentes e serviços `proceso` | O limite de tempo e os processos em segundo plano |
| Docker com Compose v2 | Opcional | Os serviços `compose` |
| Konsole ou outro terminal | Opcional | Abrir sessões fora do ManAgents e “Attach” em um agente. O Konsole é o padrão; muda-se com `terminal` na configuração |
| Obsidian | Opcional | Ler e editar o cofre com conforto; serve qualquer editor |

## Instalação

São duas peças: o comando `managents`, que faz o trabalho, e o aplicativo, que é a janela dele.

### O comando `managents`

Com [pipx](https://pipx.pypa.io):

```bash
pipx install git+https://github.com/jesussb-dev/managents    # instala o comando `managents` em ~/.local/bin
```

Não instala dependências de Python. As bibliotecas da web (three.js, xterm.js) e a fonte (Outfit) vêm
incluídas, sem CDN.

Para desenvolver, basta um link: `ln -s "$PWD/bin/managents" ~/.local/bin/managents`. Use uma forma ou a outra,
porque as duas ocupam o mesmo lugar.

Sem o aplicativo, o comando basta para usar o [painel web](#painel-web).

### Instalar o aplicativo de desktop

Instale antes o comando acima: o aplicativo precisa dele. Depois, baixe o `.tar.gz` de
[Releases](https://github.com/jesussb-dev/managents/releases) (x86_64, a partir do Ubuntu 24.04, ou Arch) e execute o instalador:

```bash
sudo pacman -S --needed gtk4 libadwaita vte4    # Arch
sudo apt install libgtk-4-1 libadwaita-1-0 libvte-2.91-gtk4-0    # Ubuntu 24.04
tar xzf managents-escritorio-*.tar.gz
managents-escritorio-*/instalar.sh
```

Vai para `~/.local`, sem `sudo`, e aparece no menu como “ManAgents”. Para atualizar, faça o mesmo com o novo download;
`instalar.sh --uninstall` o remove sem tocar nas suas notas nem nas suas sessões.

### Compilar o aplicativo

```bash
sudo pacman -S --needed base-devel rust gtk4 libadwaita vte4    # Arch
sudo apt install build-essential pkg-config libgtk-4-dev libadwaita-1-dev libvte-2.91-gtk4-dev    # Ubuntu 24.04; Rust, com rustup
git clone https://github.com/jesussb-dev/managents && cd managents
escritorio/abrir.sh           # projetos inventados
escritorio/abrir.sh --real    # os seus
escritorio/instalar.sh        # compila e coloca no menu
```

Na primeira vez, a compilação leva alguns minutos. Com `--real` ele usa seu cofre e seus projetos, então siga antes os
[primeiros passos](#primeiros-passos).

## Primeiros passos

Experimente antes com projetos inventados:

```bash
managents-escritorio --demo    # no aplicativo
managents --demo               # no navegador
```

A demonstração vive em uma pasta temporária que é apagada ao sair. Não lê nem mexe nos seus projetos, não gasta
tokens e não precisa do Claude Code: abre no lugar dele um programa que simula um turno quando você escreve
algo.

Para usá-lo com os seus:

1. **Crie o cofre** em `~/Boveda`, com [`managents/ejemplo/en/Boveda`](managents/ejemplo/en/Boveda) (em inglês) como
   modelo. Copie pelo menos `Agente/`, `Plantillas/` e `Inicio.md`; os projetos de exemplo mostram o formato
   (`{{proyectos}}` e `{{hace:N}}` são espaços que a demonstração preenche).
2. **Abra o ManAgents** pelo menu; ele inicia o que for preciso. Se preferir o navegador, execute `managents`.
3. **Escolha um projeto.** Aparecem todas as pastas de `~/Projects`. Nas que não têm ficha, “Create overview”
   abre uma sessão que a escreve a partir do repositório. Para começar um do zero, clique em “+”.
4. **Clique em “New session”** e trabalhe. Ao terminar, digite `/bitacora` (instalada à parte, veja abaixo).

### Idioma

O ManAgents inicia no idioma do sistema, ou em inglês se não tiver textos nele, como é o caso do português. O
botão redondo do cabeçalho muda o idioma, mantém as sessões abertas e lembra a sua escolha. As notas novas, as
instruções dos agentes e seus relatórios são escritos nesse idioma; as notas que você já tem não são alteradas.

Os nomes dentro do cofre ficam em espanhol em todos os idiomas, porque o ManAgents os procura:

| Nome | O que é |
|---|---|
| `Boveda/` | O cofre |
| `Ficha.md` | A ficha do projeto. Seu cabeçalho tem `proyecto` (nome), `resumen` (resumo; opcionalmente `resumen_en` e `resumen_es`, para cada idioma da interface), `ruta` (caminho do repositório), `estado` (estado) e `actualizada` (atualizada) |
| `Tareas.md`, `Tareas-hechas.md` | Tarefas abertas e tarefas concluídas |
| `Bitacora.md` | O diário |
| `Mapa.md` | O mapa: onde está cada coisa no repositório |
| `Informes/` | Os relatórios dos agentes que você guardou |
| `Plantillas/`, `Agente/` | Modelos; regras e lições para o agente |
| `#auto`, `#revisar` | Uma tarefa que um agente pode pegar; uma que ele deixou para você revisar |

### Configuração

Opcional, em `~/.config/managents/config.json`. Há um [exemplo](managents/ejemplo/en/config.json). As chaves também
são em espanhol:

| Chave | O que é | Padrão |
|---|---|---|
| `boveda`, `proyectos` | Pastas das notas e dos repositórios | `~/Boveda`, `~/Projects` |
| `sesiones`, `codex`, `opencode` | Onde cada ferramenta guarda seus dados | Seus lugares de sempre |
| `cache`, `datos` | O que pode ser regenerado e o que é guardado | `~/.cache/managents`, `~/.local/share/managents` |
| `papelera` | A lixeira do sistema, para onde vão os projetos apagados | `~/.local/share/Trash` |
| `terminal` | Comando que abre o terminal externo; `{dir}` é o projeto | Konsole |
| `aviso_contexto` | Tokens a partir dos quais uma sessão é considerada pesada | 150000 |
| `tope_resumen` | Caracteres do resumo inicial | 7000 |
| `servicios` | Serviços de cada projeto | Nenhum |
| `tope_agente` | Minutos que um agente pode trabalhar | 30 |
| `modelo_agente` | Modelo pré-selecionado ao lançar um agente | Nenhum |
| `herramienta`, `herramientas` | Ferramenta padrão; modelo e executável do OpenCode | `claude-code`; o que for detectado |

## A skill `/bitacora`

O resumo com que cada sessão começa sai do cofre, então alguém precisa mantê-lo em dia. Disso cuida
[`skills/en/bitacora`](skills/en/bitacora/SKILL.md), uma skill do Claude Code (*bitácora* é “diário de bordo”
em espanhol): ao terminar de trabalhar você digita `/bitacora` e o Claude anota o necessário para continuar
outro dia em uma sessão nova, em vez de retomar a anterior com todo o seu contexto.

Na pasta do projeto dentro do cofre:

| Nota | O que ela faz |
|---|---|
| `Bitacora.md` | Adiciona no topo uma entrada de no máximo 8 linhas: o que foi feito, o que foi verificado, o que falta, o próximo passo, a branch e o commit |
| `Tareas.md` | Move as tarefas concluídas para `Tareas-hechas.md` e adiciona as novas, as mais urgentes primeiro |
| `Mapa.md` | Anota onde está o que foi difícil de encontrar no repositório |
| `Ficha.md` | Atualiza o estado, só se tiver mudado |

Se surgiu uma lição útil para outros projetos, ela a propõe e só a salva se você aceitar. Se um programa
conseguir verificá-la, ela pergunta se deve adicioná-la também como [regra](#regras-que-são-cumpridas). No final,
faz um commit no repositório do cofre; no do projeto ela não mexe.

O ManAgents mostra o que ela escreve: “Next step” aparece na cabine como “Where to pick up”, e a última entrada e
as cinco primeiras tarefas entram no resumo da sessão seguinte.

A instalação com pipx não a inclui. Para tê-la em todos os seus projetos:

```bash
mkdir -p ~/.claude/skills/bitacora
curl -fsSL https://raw.githubusercontent.com/jesussb-dev/managents/main/skills/en/bitacora/SKILL.md \
  -o ~/.claude/skills/bitacora/SKILL.md
```

Ela supõe que o cofre está em `~/Boveda` e que é um repositório git (`git init`). Se o seu estiver em outro
lugar, mude o caminho nesse arquivo.

## Desenvolvimento

```bash
python3 -m unittest discover -s tests -t .
```

O código e seus comentários estão em espanhol. Cada texto da tela está em espanhol no código e traduzido em
`managents/textos/en.json`; um teste falha se faltar algum. Para adicionar um idioma à interface, veja o começo de
[`managents/idioma.py`](managents/idioma.py).

Os estilos usam Tailwind e já estão compilados em `managents/web/estilo.css`. Só se você mudar classes da
interface ou `estilos/entrada.css`:

```bash
npm install            # uma vez: instala o Tailwind como ferramenta de desenvolvimento
npm run css            # gera managents/web/estilo.css de novo
```

O aplicativo de desktop fica em `escritorio/`, com seus próprios testes:

```bash
cd escritorio && cargo test --locked
```

## Documentação

Em espanhol:

- [Projeto](docs/diseno.md): como é feito e por quê, a API e a configuração.
- [A sessão no navegador](docs/diseno-sesion-en-navegador.md): o terminal, “Live” e a órbita.
- [Regras que são cumpridas](docs/diseno-reglas.md): o que cada controle cobre e o que não cobre.
- [Aplicativo de desktop](escritorio/PARIDAD.md): o que já faz e o que falta em relação à web.
- [Claude Code](docs/herramientas/claude-code.md), [OpenCode](docs/herramientas/opencode.md) e
  [Codex](docs/herramientas/codex.md): como cada um é integrado e quais são seus limites.

## Licença

[MIT](LICENSE). O que está em `managents/web/vendor/` mantém a sua, nos arquivos `LICENSE-*.txt` dessa pasta.
