from django.test import SimpleTestCase
from django.urls import reverse


class ConverterWorkspaceTests(SimpleTestCase):
    def test_workspace_keeps_selected_tools_and_drops_secondary_sections(self):
        response = self.client.get(reverse('converter_index'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Start Converting')
        self.assertContains(response, 'Complete PDF Utility Studio')
        self.assertContains(response, 'Merge Multiple PDFs')
        self.assertContains(response, 'Protect PDF with Password')
        self.assertContains(response, 'AI Assistant')
        self.assertNotContains(response, 'Complimentary Conversion Tools')
        self.assertNotContains(response, 'Word to PDF Converter')
        self.assertNotContains(response, 'Image to PDF Converter')
        self.assertNotContains(response, 'Keep Your Work Organized')
        self.assertNotContains(response, 'Converter highlights')
