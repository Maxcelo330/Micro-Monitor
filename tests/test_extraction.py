import unittest
from unittest.mock import patch
from extractors.labeled import suggest
import monitor

class ExtractionTest(unittest.TestCase):
    def test_explicit_labels_keep_evidence_and_do_not_assume_time(self):
        fields=suggest([('Texto del correo','Equipo: Llenadora ficticia\nPunto: Boquilla 7\nFecha de muestreo: 2026-12-01\nResultado: 2 UFC'), ('OCR de foto.png','Responsable: Analista ficticio\nFecha resultado: 2026-12-02')])
        self.assertEqual(fields['point']['value'],'Boquilla 7')
        self.assertEqual(fields['result']['evidence'][0]['excerpt'],'Resultado: 2 UFC')
        self.assertEqual(fields['person']['evidence'][0]['origin'],'OCR de foto.png')
        self.assertNotIn('sampled_at',fields)
        self.assertEqual(fields['result_date']['value'],'2026-12-02')
    def test_conflicting_labels_are_not_prefilled(self):
        fields=suggest([('Correo','Punto: Boquilla 1\nPunto: Boquilla 2\nFecha de muestreo: 2026-12-01 09:15\nFecha resultado: 2026-31-02')])
        self.assertTrue(fields['point']['ambiguous'])
        self.assertEqual(fields['point']['value'],'')
        self.assertEqual(fields['sampled_at']['value'],'2026-12-01T09:15')
        self.assertNotIn('result_date',fields)
    def test_ambiguous_export_never_combines_individual_messages(self):
        sid='a'*64
        with patch.object(monitor,'source_records',return_value=[{'id':sid,'type':'Exportación WhatsApp','body':'Punto: Uno\nResultado: Dos'}]):
            self.assertEqual(monitor.source_suggestions(sid)['fields'],{})
