# =============================================================================
# CRUD com Flet + SQLite
# Funcionalidades: listar, buscar, adicionar, atualizar e deletar registros,
# com diálogo de confirmação para atualizar e deletar.
# =============================================================================

import os
import sqlite3

import flet as ft

# Caminho do arquivo do banco. Fica sempre na mesma pasta do main.py,
# independentemente de onde o programa for executado.
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "banco.db")


# =============================================================================
# CAMADA DE BANCO DE DADOS (SQLite)
# Todo o SQL fica isolado nesta classe. A interface só chama os métodos.
# =============================================================================
class Database:
    def __init__(self, path: str = DB_PATH):
        self.path = path
        # Garante que a tabela exista assim que o objeto é criado
        self._criar_tabela()

    def _conectar(self):
        # Abre uma conexão com o arquivo (o SQLite cria o arquivo se não existir)
        return sqlite3.connect(self.path)

    def _criar_tabela(self):
        # IF NOT EXISTS evita erro caso a tabela já exista.
        # O id é gerado automaticamente (1, 2, 3...) e o nome é obrigatório.
        with self._conectar() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS dados (
                    id   INTEGER PRIMARY KEY AUTOINCREMENT,
                    nome TEXT NOT NULL
                )
                """
            )

    # ---- READ (leitura) -----------------------------------------------------
    def listar(self, filtro: str = ""):
        """Lista registros. Se houver filtro, busca por nome ou por id."""
        filtro = filtro.strip()
        with self._conectar() as conn:
            # Sem filtro: retorna tudo, ordenado pelo id
            if not filtro:
                return conn.execute(
                    "SELECT id, nome FROM dados ORDER BY id"
                ).fetchall()
            # Com filtro: o nome pode conter o texto (LIKE) ou o id ser igual
            return conn.execute(
                """
                SELECT id, nome FROM dados
                WHERE nome LIKE ? OR CAST(id AS TEXT) = ?
                ORDER BY id
                """,
                (f"%{filtro}%", filtro),
            ).fetchall()

    # ---- CREATE (criação) ---------------------------------------------------
    def inserir(self, nome: str):
        # Os "?" são placeholders: protegem contra SQL injection
        with self._conectar() as conn:
            conn.execute("INSERT INTO dados (nome) VALUES (?)", (nome,))

    # ---- UPDATE (atualização) -----------------------------------------------
    def atualizar(self, id_: int, nome: str):
        with self._conectar() as conn:
            conn.execute("UPDATE dados SET nome = ? WHERE id = ?", (nome, id_))

    # ---- DELETE (exclusão) --------------------------------------------------
    def deletar(self, id_: int):
        with self._conectar() as conn:
            conn.execute("DELETE FROM dados WHERE id = ?", (id_,))


# =============================================================================
# INTERFACE (Flet)
# A função main recebe a "page", que representa a janela do aplicativo.
# =============================================================================
def main(page: ft.Page):
    # ---- Configuração da janela ---------------------------------------------
    page.title = "CRUD SQLITE e FLET"
    page.theme_mode = ft.ThemeMode.DARK
    page.window.width = 560
    page.window.height = 700
    page.padding = 10

    # Objeto que acessa o banco de dados
    db = Database()

    # ---- Helpers de diálogo -------------------------------------------------
    # O Flet mudou a forma de abrir/fechar diálogos na versão 0.70.
    # Estas funções usam a API nova se ela existir, ou a antiga caso contrário.
    def abrir(dlg):
        if hasattr(page, "show_dialog"):  # Flet >= 0.70
            page.show_dialog(dlg)
        else:  # Flet < 0.70
            page.open(dlg)

    def fechar(dlg):
        if hasattr(page, "pop_dialog"):  # Flet >= 0.70
            page.pop_dialog()
        else:  # Flet < 0.70
            page.close(dlg)

    # ---- Controles principais -----------------------------------------------
    # Campo de busca: a cada letra digitada, a lista é recarregada com o filtro
    campo_busca = ft.TextField(
        hint_text="Buscar por nome ou id",
        prefix_icon=ft.Icons.SEARCH,
        border_radius=8,
        on_change=lambda e: carregar_lista(),
    )

    # Campo para digitar um novo registro (Enter também adiciona)
    campo_novo = ft.TextField(
        hint_text="Adicione novos dados",
        border_radius=8,
        on_submit=lambda e: adicionar(e),
    )

    # Área rolável onde os registros são exibidos
    lista = ft.ListView(expand=True, spacing=0)

    # ---- Diálogo de confirmação (reutilizado por Atualizar e Deletar) --------
    texto_confirma = ft.Text("")

    def cancelar_confirmacao(e):
        fechar(confirma)
        # Volta para a edição, caso a pessoa tenha desistido da ação
        if confirma.data and confirma.data.get("voltar"):
            abrir(dialogo)

    def confirmar(e):
        # Pega a ação guardada (atualizar ou deletar), fecha o diálogo e executa
        acao = confirma.data["acao"]
        fechar(confirma)
        acao()

    botao_confirmar = ft.Button("Confirmar", on_click=confirmar)

    # O diálogo é criado uma vez; título, texto e ação mudam a cada uso
    confirma = ft.AlertDialog(
        modal=True,  # bloqueia cliques no resto da tela enquanto está aberto
        title=ft.Text(""),
        content=texto_confirma,
        actions=[
            ft.TextButton("Cancelar", on_click=cancelar_confirmacao),
            botao_confirmar,
        ],
        actions_alignment=ft.MainAxisAlignment.END,
    )

    def pedir_confirmacao(titulo, mensagem, acao, perigoso=False):
        """Configura e abre o diálogo de confirmação.

        acao     -> função que será executada se a pessoa confirmar
        perigoso -> se True, o botão Confirmar fica vermelho (usado no deletar)
        """
        confirma.title.value = titulo
        texto_confirma.value = mensagem
        confirma.data = {"acao": acao, "voltar": True}
        if perigoso:
            botao_confirmar.bgcolor = ft.Colors.RED_400
            botao_confirmar.color = ft.Colors.WHITE
        else:
            botao_confirmar.bgcolor = None
            botao_confirmar.color = None
        abrir(confirma)

    # ---- Diálogo de edição ---------------------------------------------------
    campo_editar = ft.TextField(label="Editar", autofocus=True)

    def atualizar(e):
        # dialogo.data guarda (id, nome atual) do item que está sendo editado
        id_, nome_atual = dialogo.data
        novo_nome = campo_editar.value.strip()

        # Não permite gravar um nome vazio
        if not novo_nome:
            campo_editar.error_text = "O nome não pode ficar vazio"
            page.update()
            return

        # Nada mudou: apenas fecha, sem pedir confirmação
        if novo_nome == nome_atual:
            fechar(dialogo)
            return

        # Ação que só roda se a pessoa confirmar
        def executar():
            db.atualizar(id_, novo_nome)
            confirma.data["voltar"] = False
            carregar_lista()

        fechar(dialogo)
        pedir_confirmacao(
            "Confirmar atualização",
            f'Alterar o registro {id_} de "{nome_atual}" para "{novo_nome}"?',
            executar,
        )

    def deletar(e):
        id_, nome_atual = dialogo.data

        # Ação que só roda se a pessoa confirmar
        def executar():
            db.deletar(id_)
            carregar_lista()

        fechar(dialogo)
        pedir_confirmacao(
            "Confirmar exclusão",
            f'Deseja realmente deletar o registro {id_} ("{nome_atual}")?\n'
            "Esta ação não pode ser desfeita.",
            executar,
            perigoso=True,
        )

    # Diálogo de edição: criado uma vez e reaproveitado a cada clique na lista
    dialogo = ft.AlertDialog(
        modal=True,
        title=ft.Text(""),  # preenchido em abrir_dialogo ("Editar id X")
        content=campo_editar,
        actions=[
            ft.Button(
                "Deletar",
                bgcolor=ft.Colors.RED_400,
                color=ft.Colors.WHITE,
                on_click=deletar,
            ),
            ft.TextButton("Cancelar", on_click=lambda e: fechar(dialogo)),
            ft.TextButton("Atualizar", on_click=atualizar),
        ],
        actions_alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
    )

    def abrir_dialogo(e):
        # Chamada ao clicar em um item; e.control.data traz (id, nome) dele
        id_, nome = e.control.data
        dialogo.data = (id_, nome)
        dialogo.title.value = f"Editar id {id_}"
        campo_editar.value = nome
        campo_editar.error_text = None  # limpa erro de uma edição anterior
        abrir(dialogo)

    # ---- Lista de registros --------------------------------------------------
    def carregar_lista():
        """Redesenha a lista com os dados do banco, respeitando a busca."""
        lista.controls.clear()
        registros = db.listar(campo_busca.value or "")

        # Mensagem exibida quando não há nenhum resultado
        if not registros:
            lista.controls.append(
                ft.Container(
                    content=ft.Text(
                        "Nenhum registro encontrado",
                        italic=True,
                        color=ft.Colors.GREY_500,
                    ),
                    padding=ft.Padding(left=15, top=20, right=15, bottom=0),
                )
            )

        # Um item para cada registro: nome em negrito e id embaixo
        for id_, nome in registros:
            lista.controls.append(
                ft.ListTile(
                    title=ft.Text(nome, weight=ft.FontWeight.BOLD),
                    subtitle=ft.Text(str(id_)),
                    data=(id_, nome),  # guardado para uso ao clicar
                    on_click=abrir_dialogo,
                    content_padding=ft.Padding(left=15, top=8, right=15, bottom=8),
                )
            )
        page.update()  # redesenha a tela

    def adicionar(e):
        nome = campo_novo.value.strip()
        if not nome:  # ignora entrada vazia
            return
        db.inserir(nome)
        campo_novo.value = ""  # limpa o campo
        carregar_lista()
        campo_novo.focus()  # devolve o cursor ao campo

    # ---- Layout da tela (de cima para baixo) ---------------------------------
    page.add(
        ft.Text("CRUD SQLITE e FLET", size=20, weight=ft.FontWeight.BOLD),
        campo_busca,
        campo_novo,
        ft.TextButton("Adicionar novos dados", on_click=adicionar),
        lista,
    )

    # Mostra os dados já salvos assim que o app abre
    carregar_lista()


# =============================================================================
# PONTO DE ENTRADA
# Só executa quando o arquivo é rodado diretamente (python main.py)
# =============================================================================
if __name__ == "__main__":
        ft.run(main)
