import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests

from bot_telegram import (
    esta_autorizado,
    frase_do_dia,
    guardar_entrada,
    ids_autorizados,
    interpretar_lembrete,
    ler_entradas,
    urls_de_saude,
    verificar_saude,
)


class TestAutorizacao(unittest.TestCase):
    def test_ids(self):
        self.assertEqual(ids_autorizados("123, 456,abc,"), {123, 456})
        self.assertEqual(ids_autorizados(None), set())
        self.assertEqual(ids_autorizados(""), set())

    def test_autorizado(self):
        self.assertTrue(esta_autorizado(123, {123}))
        self.assertFalse(esta_autorizado(999, {123}))
        self.assertFalse(esta_autorizado(123, set()))
        self.assertFalse(esta_autorizado(None, {123}))


class TestLembrete(unittest.TestCase):
    def test_iso(self):
        quando, texto = interpretar_lembrete("2026-12-20 15:00 culto de Natal")
        self.assertEqual(quando, datetime(2026, 12, 20, 15, 0))
        self.assertEqual(texto, "culto de Natal")

    def test_dia_mes(self):
        quando, _ = interpretar_lembrete("20/12 09:30 mercado", hoje=date(2026, 12, 18))
        self.assertEqual(quando, datetime(2026, 12, 20, 9, 30))

    def test_dia_mes_passado_vai_para_ano_seguinte(self):
        quando, _ = interpretar_lembrete("05/01 09:30 ano novo", hoje=date(2026, 12, 18))
        self.assertEqual(quando, datetime(2027, 1, 5, 9, 30))

    def test_amanha(self):
        quando, _ = interpretar_lembrete("amanhã 08:00 treino", hoje=date(2026, 12, 18))
        self.assertEqual(quando, datetime(2026, 12, 19, 8, 0))

    def test_invalidos(self):
        for mau in ["", "lembra-me disto", "2026-13-40 15:00 x", "20/12 25:99 x"]:
            with self.assertRaises(ValueError):
                interpretar_lembrete(mau, hoje=date(2026, 12, 18))


class TestEspanhol(unittest.TestCase):
    def test_deterministica(self):
        self.assertEqual(frase_do_dia(date(2026, 12, 18)), frase_do_dia(date(2026, 12, 18)))

    def test_muda_com_o_dia(self):
        frases = {frase_do_dia(date(2026, 12, d)) for d in range(1, 29)}
        self.assertGreater(len(frases), 10)


class _Resposta:
    def __init__(self, status_code):
        self.status_code = status_code


class TestGuardar(unittest.TestCase):
    def test_local_sem_webhook(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "dados.jsonl"
            destino = guardar_entrada({"tipo": "ideia", "texto": "x"}, caminho)
            self.assertIn("localmente", destino)
            self.assertEqual(ler_entradas(caminho)[0]["texto"], "x")

    def test_webhook_ok_nao_guarda_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "dados.jsonl"
            destino = guardar_entrada(
                {"tipo": "captura", "texto": "y"},
                caminho,
                webhook_url="https://exemplo.invalid/hook",
                poster=lambda url, json, timeout: _Resposta(200),
            )
            self.assertEqual(destino, "enviado para o n8n")
            self.assertEqual(ler_entradas(caminho), [])

    def test_webhook_falha_cai_para_local(self):
        def poster_que_falha(url, json, timeout):
            raise requests.ConnectionError("sem rede")

        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "dados.jsonl"
            destino = guardar_entrada(
                {"tipo": "captura", "texto": "z"},
                caminho,
                webhook_url="https://exemplo.invalid/hook",
                poster=poster_que_falha,
            )
            self.assertIn("localmente", destino)
            self.assertEqual(len(ler_entradas(caminho)), 1)


class TestSaude(unittest.TestCase):
    def test_urls(self):
        self.assertEqual(
            urls_de_saude("n8n=https://a.example, postiz=https://b.example"),
            {"n8n": "https://a.example", "postiz": "https://b.example"},
        )
        self.assertEqual(urls_de_saude(None), {})

    def test_verificar(self):
        def getter(url, timeout):
            if "mau" in url:
                raise requests.Timeout()
            return _Resposta(200)

        resultados = verificar_saude(
            {"bom": "https://bom.example", "mau": "https://mau.example"}, getter=getter
        )
        self.assertEqual(resultados[0], ("bom", True, "HTTP 200"))
        self.assertEqual(resultados[1][1], False)


if __name__ == "__main__":
    unittest.main()
