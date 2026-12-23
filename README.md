# RequisitoCV

[Português](#português) · [English](#english)

## Português

Compare seu currículo com uma vaga, confira a evidência por requisito e revise uma versão adaptada. A interface distingue requisitos obrigatórios e desejáveis e mostra evidências, divergências, indícios parciais e pontos a confirmar. A adaptação passa pela sua revisão antes do download.

[Demonstração com dados fictícios](docs/demo.md) · [Segurança](SECURITY.md) · [Licença MIT](LICENSE)

![Comparação local de uma vaga fictícia e um currículo de demonstração](docs/comparison.png)

### Executar no Windows

1. Configure Python 3.11.5 ou superior (recomendado 3.12). Na pasta extraída do ZIP, crie o ambiente e instale as dependências.
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Configure o Ollama em [modo exclusivamente local](https://docs.ollama.com/faq). Com o servidor disponível em `127.0.0.1:11434`, execute `ollama pull qwen3:4b`. Em uma instalação portátil, execute `ollama serve` com `OLLAMA_NO_CLOUD=1` definido no ambiente do servidor. A variável `REQUISITOCV_MODEL` seleciona outro modelo local disponível.
3. Para exportação em PDF e prévia do modelo, prepare o LibreOffice local. O aplicativo encontra a instalação padrão no Windows ou o executável indicado em `REQUISITOCV_OFFICE`.
4. Abra `RequisitoCV.bat`. O navegador abre em um endereço local. Use `Ctrl+C` para encerrar.

Para executáveis portáteis, use `local-settings.json` na raiz com as chaves opcionais `ollama` (executável), `office` (executável) e `models` (pasta dos modelos). Caminhos relativos são resolvidos a partir da pasta do app. O lançador pode iniciar um servidor Ollama local quando a porta estiver livre.

### Comparar e exportar

- Cole a descrição ou importe um anúncio público pelo link. Revise o texto antes de comparar. Cole o texto do currículo ou importe DOCX ou PDF textual. O app identifica o cargo e a empresa pelo título ou por expressões da descrição, em português ou inglês. Para anúncios bloqueados, abra o link pelo navegador e copie o título e a descrição. **Colar descrição** usa a área de transferência apenas ao clicar. Também é possível usar Ctrl+V.
- A tela mostra a etapa atual e o tempo decorrido. A comparação separa critérios escritos em parágrafos ou listas, procura evidências diretas e usa o Ollama local para avaliar os itens restantes. Condições de pagamento e etapas de seleção são filtradas. Anúncios sem divisões claras podem exigir correções no texto. Há um limite de 32 itens. Compare novamente depois de alterar a entrada. Sem mudanças, o app reaproveita a análise da aba.
- Confira os trechos usados em cada resultado. A cobertura conta os requisitos com evidência entre os itens avaliados, incluindo os desejáveis. Características de perfil sugeridas ficam à parte. Estudos superiores podem sustentar o requisito de ensino médio por inferência. Conhecimento do Pacote Office, por si só, é um indício parcial para um programa específico. A busca explícita pelo primeiro emprego pode indicar um diferencial ausente. A lista de termos indica ocorrências literais e a IA pode identificar atividades equivalentes. Nenhuma dessas medidas prevê aprovação.
- Em **Adaptar currículo**, o editor abre enquanto a IA prepara uma sugestão. Confira **Cargo para o objetivo** na comparação. Se o título estiver ausente, informe o cargo ou deixe o app usar as atividades que reconhecer. O objetivo aparece antes do resumo. As responsabilidades orientam a redação sem inflar a contagem de requisitos. A seleção considera os termos da vaga, as habilidades declaradas e as ações descritas nos projetos. Em **Ajustes para esta vaga**, use **Ver original**, **Desfazer** ou **Restaurar**. Confira o conteúdo que ficou fora desta versão antes de exportar. As reformulações geradas pela IA precisam de confirmação. A IA processa somente na máquina. Depois de configurar as ferramentas, a descrição colada e os arquivos locais podem ser usados offline.
- O rascunho incorpora as características pessoais reconhecidas no anúncio. A vontade de aprender pode aparecer no resumo e o trabalho em equipe em habilidades. O aviso **Perfil da vaga** destaca sugestões sem declaração direta no original. Mantenha somente o que descreve você. Em **Dicas e perguntas**, complete fatos em aberto, como o uso de um equipamento. Edite a resposta e escolha **Confirmar e incluir** ou **Pular**. Use **Desfazer inclusão** para remover uma resposta. A comparação continua referente ao original.
- **ATS padrão** usa uma coluna, contatos centralizados, objetivo e resumo, habilidades, formação, cursos, idiomas, atividades, experiência e projetos conforme o conteúdo disponível. A prévia do PDF e os downloads em DOCX e PDF verificam a ordem do texto extraído. Os perfis documentados de Greenhouse e Lever são reconhecidos pelo endereço importado. Os demais usam o perfil geral. A empresa decide a triagem também a partir de suas regras e perguntas da candidatura.
- **Modelo DOCX personalizado** usa controles de conteúdo do Word com etiquetas `reqcv.name`, `reqcv.contact`, `reqcv.body`, `reqcv.summary`, `reqcv.experience`, `reqcv.education`, `reqcv.skills`, `reqcv.projects`, `reqcv.courses`, `reqcv.languages` e `reqcv.other`. Use `reqcv.body` para todas as seções em um único campo, ou distribua o conteúdo pelos campos individuais. Baixe os exemplos dentro do app. O controle de imagem `reqcv.photo` precisa ter uma imagem de exemplo na posição desejada, com o tamanho final do espaço. Se ele existir, o aplicativo pede uma foto JPEG ou PNG e preenche aquela posição.
- O aplicativo aceita até 7 MB por arquivo. PDFs digitalizados podem ser inseridos como texto. Alguns anúncios precisam ser colados quando o portal exige autenticação ou carrega o conteúdo só no navegador. O primeiro recorte usa modelos DOCX com campos preparados. Confira a prévia antes de baixar e seu documento final no editor que você usa.

O botão de tema alterna entre claro e escuro. O navegador guarda apenas a preferência de tema para o endereço local em uso. Os textos e arquivos ficam na sessão local. **Limpar sessão** apaga o conteúdo em uso na aba. A prévia usa uma conversão temporária local e o arquivo baixado permanece onde foi salvo.

### Verificação

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\RequisitoCV.bat --check
```

A suíte cobre validação de evidências, exportação ATS, posição do campo da foto e a integração com o LibreOffice quando disponível. As vagas usadas nos testes são fictícias. Para avaliar a IA local, compare um anúncio e um currículo com o Ollama em execução e confira as citações.

## English

Compare a résumé with a job posting, review evidence for each requirement and draft an adapted résumé. The Brazilian Portuguese interface identifies confirmed matches, gaps and uncertain requirements.

[Try the fictional example](docs/demo.md) · [Security](SECURITY.md) · [MIT license](LICENSE)

### Run on Windows

1. Set up Python 3.11.5 or later (3.12 recommended). Run `python -m venv .venv` from the extracted ZIP and install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Set up [local-only Ollama](https://docs.ollama.com/faq) on `127.0.0.1:11434` and pull `qwen3:4b`. Use `REQUISITOCV_MODEL` to select another locally available model.
3. Install or configure local LibreOffice for PDF and visual DOCX previews. Set `REQUISITOCV_OFFICE` to its executable when it is outside the default Windows installation path.
4. Open `RequisitoCV.bat`. Press `Ctrl+C` in the terminal to stop the app.

### Compare and export

Paste a job description or import a public posting, then paste a résumé or upload a DOCX or text-based PDF. Review the detected role, employer and quoted evidence. The app extracts requirements from lists or paragraphs, checks specific evidence and sends the remaining items to the local model for comparison against numbered résumé excerpts. Check the extracted text carefully for unstructured postings. Up to 32 items are compared. Coverage counts supported items across required and preferred criteria, excluding suggested personal attributes. Higher education can support a high school minimum by inference. Office suite knowledge only partially supports a specific application. A stated first job search may reveal a missing preference. Literal terms are displayed separately from semantic matches. These measures cannot predict a hiring decision.

The editor opens while the AI suggests a rewrite. Review **Cargo para o objetivo** to correct the title or fill in a missing title. Duties can guide the objective and summary without being counted as additional requirements. Relevant skills and project examples take priority. Use **Restaurar** to bring back a section left out of this draft. The draft automatically includes personal qualities requested in the posting. Review the suggested wording under **Perfil da vaga** and keep only what is true. Inspect the original and undo individual changes. Review the objective and accept only accurate suggestions. In **Dicas e perguntas**, check remaining factual questions. For example, a project may remind you of a device you used. Describe what you actually did with it. Edit the suggestion and use **Confirmar e incluir** to add it to the draft, **Pular** to skip it or **Desfazer inclusão** to undo it. The original analysis remains unchanged. The app can compare pasted descriptions offline after setup. It provides a single-column ATS DOCX and text PDF with a reading-order check, as well as custom DOCX output from tagged Word content controls. Sample templates are available inside the app. A template requests a photo when it contains the `reqcv.photo` picture control with a placeholder drawing.

Use the light/dark theme switch to change the interface. Only the theme preference is stored in browser storage for the current local address. Preview the ATS PDF before downloading. Each upload is limited to 7 MB. Paste text from scans and from job sites that require authentication or browser-rendered content. Check the preview and review the generated file in your document editor. Hiring decisions remain with the employer. Résumé data is kept in the local session and can be cleared with **Limpar sessão**.

Run `python -m unittest discover -s tests -v` in the project environment and `RequisitoCV.bat --check` to verify the package.

## Licença / License

O código está disponível sob a [licença MIT](LICENSE). O ZIP inclui o lançador e o código. Python, Ollama, o modelo e o LibreOffice são obtidos separadamente e seguem suas próprias licenças.

The code is distributed under the [MIT license](LICENSE). The ZIP includes the launcher and source code. Python, Ollama, the model and LibreOffice are separate downloads under their respective licenses.
