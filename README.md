# RequisitoCV

[Português](#português) · [English](#english)

## Português

Compare seu currículo com uma vaga, confira a evidência por requisito e revise uma versão adaptada. A interface distingue requisitos obrigatórios e desejáveis e mostra comprovados, divergências e pontos a confirmar. A adaptação passa pela sua revisão antes do download.

### Executar no Windows

1. Configure Python 3.10 ou superior. Na pasta extraída do ZIP, crie o ambiente e instale as dependências.
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Configure o Ollama em [modo exclusivamente local](https://docs.ollama.com/faq). Com o servidor disponível em `127.0.0.1:11434`, execute `ollama pull qwen3:4b`. Em uma instalação portátil, execute `ollama serve` com `OLLAMA_NO_CLOUD=1` definido no ambiente do servidor. A variável `REQUISITOCV_MODEL` seleciona outro modelo local disponível.
3. Para exportação em PDF e prévia do modelo, prepare o LibreOffice local. O aplicativo encontra a instalação padrão no Windows ou o executável indicado em `REQUISITOCV_OFFICE`.
4. Abra `RequisitoCV.bat`. O navegador abre em um endereço local. Use `Ctrl+C` para encerrar.

Para executáveis portáteis, use `local-settings.json` na raiz com as chaves opcionais `ollama` (executável), `office` (executável) e `models` (pasta dos modelos). Caminhos relativos são resolvidos a partir da pasta do app. O lançador pode iniciar um servidor Ollama local quando a porta estiver livre.

### Comparar e exportar

- Cole a descrição ou importe um anúncio público pelo link. Revise o texto antes de comparar. Cole o texto do currículo ou importe DOCX ou PDF textual. Há exemplos fictícios de dados, administração e atendimento para experimentar o fluxo.
- Confira os trechos usados em cada resultado, selecione **Adaptar currículo** e revise ou aceite as sugestões. A IA processa somente na máquina. Depois de configurar as ferramentas, a descrição colada e os arquivos locais podem ser usados offline.
- **ATS padrão** gera DOCX ou PDF textual e verifica a ordem de leitura. Os perfis documentados de Greenhouse e Lever são reconhecidos pelo endereço importado. Os demais usam o perfil geral. A empresa decide a triagem também a partir de suas regras e perguntas da candidatura.
- **Modelo DOCX personalizado** usa controles de conteúdo do Word com etiquetas `reqcv.name`, `reqcv.contact`, `reqcv.body`, `reqcv.summary`, `reqcv.experience`, `reqcv.education`, `reqcv.skills`, `reqcv.projects`, `reqcv.courses`, `reqcv.languages` e `reqcv.other`. Use `reqcv.body` para todas as seções em um único campo, ou distribua o conteúdo pelos campos individuais. Baixe os exemplos dentro do app. O controle de imagem `reqcv.photo` precisa ter uma imagem de exemplo na posição desejada, com o tamanho final do espaço. Se ele existir, o aplicativo pede uma foto JPEG ou PNG e preenche aquela posição.
- O aplicativo aceita até 7 MB por arquivo. PDFs digitalizados podem ser inseridos como texto. Alguns anúncios precisam ser colados quando o portal exige autenticação ou carrega o conteúdo só no navegador. O primeiro recorte usa modelos DOCX com campos preparados. Confira a prévia antes de baixar e seu documento final no editor que você usa.

Os textos e arquivos ficam na sessão local. **Limpar sessão** apaga o conteúdo em uso na aba. A prévia usa uma conversão temporária local e o arquivo baixado permanece onde foi salvo.

### Verificação

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\RequisitoCV.bat --check
```

A suíte cobre validação de evidências, exportação ATS, posição do campo da foto e a integração com o LibreOffice quando disponível. A comparação real usa as três vagas fictícias da interface com o Ollama local.

## English

Compare a résumé with a job posting, review evidence for each requirement and draft an adapted résumé. The Brazilian Portuguese interface identifies confirmed matches, gaps and uncertain requirements.

### Run on Windows

1. Set up Python 3.10 or later. Run `python -m venv .venv` from the extracted ZIP and install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Set up [local-only Ollama](https://docs.ollama.com/faq) on `127.0.0.1:11434` and pull `qwen3:4b`. Use `REQUISITOCV_MODEL` to select another locally available model.
3. Install or configure local LibreOffice for PDF and visual DOCX previews. Set `REQUISITOCV_OFFICE` to its executable when it is outside the default Windows installation path.
4. Open `RequisitoCV.bat`. Press `Ctrl+C` in the terminal to stop the app.

### Compare and export

Paste a job description or import a public posting, then paste a résumé or upload a DOCX or text-based PDF. Review the extracted texts and evidence, then revise the AI's suggestions before exporting. The app can compare pasted descriptions offline after setup. It provides a single-column ATS DOCX and text PDF with a reading-order check, as well as custom DOCX output from tagged Word content controls. Sample templates are available inside the app. A template requests a photo when it contains the `reqcv.photo` picture control with a placeholder drawing.

Each upload is limited to 7 MB. Paste text from scans and from job sites that require authentication or browser-rendered content. Check the preview and review the generated file in your document editor. Hiring decisions remain with the employer. Résumé data is kept in the local session and can be cleared with **Limpar sessão**.

Run `python -m unittest discover -s tests -v` in the project environment and `RequisitoCV.bat --check` to verify the package.
