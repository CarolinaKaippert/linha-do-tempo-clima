# Passo a passo para publicar a Linha do Tempo do Clima

Tudo é de graça. Conte com uns 30 minutos no total, mais alguns dias esperando a aprovação do QGIS.

O repositório oficial do QGIS aceita no máximo **25 MB** por plugin. Os mapas foram recomprimidos sem perder nenhum pixel (29,6 MB → 18 MB), então o plugin vai **completo**, com os mapas dentro, e funciona offline logo depois de instalar.

---

## 1. Criar a conta e o repositório no GitHub (10 min)
1. Crie uma conta em https://github.com/signup, se ainda não tiver. Escolha um nome de usuário que você goste de mostrar no LinkedIn.
2. Clique em **+ → New repository**.
   - Repository name: `linha-do-tempo-clima`
   - Description: `Plugin QGIS: mapas anuais do clima do Brasil desde 1950, com slider de anos`
   - Marque **Public**
   - **Não** marque "Add a README", nem .gitignore, nem licença (já estão prontos aqui)
   - Clique em **Create repository**

## 2. Colocar seu usuário, nome e e-mail e gerar o ZIP (2 min)
Abra o **Terminal** do Mac e cole, trocando os três valores:

```bash
cd ~/Desktop/Pluggin/linha-do-tempo-clima
python3 ferramentas/empacotar.py --usuario SEU_USUARIO --nome "Seu Nome Completo" --email seu@email.com
```

O e-mail fica público no site do QGIS (é o contato para quem achar um bug). Pode ser pessoal ou da universidade.

O comando cria `dist/linha_do_tempo_clima.zip` (cerca de 18 MB) e confere o limite de 25 MB.

## 3. Enviar o código para o GitHub (5 min)
Na página do repositório recém-criado, clique em **uploading an existing file**.
Arraste **tudo que está dentro de** `linha-do-tempo-clima`, **menos** a pasta `dist`:
`linha_do_tempo_clima/`, `ferramentas/`, `docs/`, `README.md`, `LICENSE`, `PUBLICAR.md`, `.gitignore`.

(O `.gitignore` é um arquivo oculto. No Finder, aperte **Cmd + Shift + .** para vê-lo. Se ele não for, não tem problema.)

Escreva em "Commit changes": `Primeira versão pública` → **Commit changes**. Os mapas sobem junto; pode levar um minuto.

## 4. Criar a Release no GitHub (3 min)
É de onde as pessoas do LinkedIn vão baixar enquanto o QGIS não aprova.
1. No repositório, à direita: **Releases → Create a new release**.
2. **Choose a tag** → digite `v1.0.0` → *Create new tag*.
3. Title: `Linha do Tempo do Clima 1.0.0`
4. Arraste `dist/linha_do_tempo_clima.zip` para a caixa de anexos e espere subir.
5. **Publish release**.

## 5. Testar no seu QGIS antes de mandar (5 min)
1. No QGIS: Complementos → Gerenciar e instalar → **Instalados** → desinstale a versão antiga **Linha do Tempo do Clima** (a da pasta `clima_brasil`), para não ficar com duas.
2. **Instalar a partir do ZIP** → escolha `dist/linha_do_tempo_clima.zip`.
3. Clique no ícone e passe o slider por alguns anos.

## 6. Enviar ao repositório oficial do QGIS
1. Crie seu **OSGeo ID** (é o login do site de plugins): https://www.osgeo.org/osgeo_userid → preencha e confirme pelo e-mail.
2. Entre em https://plugins.qgis.org com esse login.
3. **Upload a plugin** → escolha `dist/linha_do_tempo_clima.zip` → confirme.
4. O site lê o `metadata.txt` e mostra erros na hora, se houver. Se reclamar de algo, me mande o print.
5. Um voluntário do QGIS aprova o plugin. Normalmente leva de alguns dias a duas semanas, e você recebe um e-mail.

Depois de aprovado, qualquer pessoa acha o plugin em Complementos → Gerenciar e instalar → buscar "Linha do Tempo do Clima".

## 7. Quando sair uma versão nova
- Mude `version=` no `metadata.txt` (por exemplo `1.0.1`) e escreva o que mudou em `changelog=`.
- Rode o `empacotar.py` de novo (sem precisar repetir usuário, nome e e-mail) e mande o novo ZIP no site do QGIS.
- Mapas novos (quando 2026 fechar): rode `ferramentas/preparar_dados.py` com saída em `linha_do_tempo_clima/dados`. Cada ano novo acrescenta só uns 0,2 MB.

## Checklist do QGIS (já feito)
- [x] Licença GPL (arquivo `LICENSE` na raiz e dentro do plugin)
- [x] `metadata.txt` com descrição em inglês, `homepage`, `repository`, `tracker`, `changelog`, `tags`
- [x] Pacote com 18 MB, abaixo dos 25 MB; sem `__pycache__`, sem ZIPs no repositório
- [x] Nome da pasta só com letras, números e `_`
- [x] README e testes (`pytest linha_do_tempo_clima/testes`)
