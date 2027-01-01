from django.test import SimpleTestCase, override_settings


@override_settings(
    ACADEMIC_HOST='academic.test',
    CONVERTER_HOST='converter.test',
    SITE_SCHEME='https',
    ALLOWED_HOSTS=['academic.test', 'converter.test', '127.0.0.1', 'localhost'],
)
class HomepageRoutingTests(SimpleTestCase):
    databases = {'default'}

    def test_local_hosts_show_combined_homepage(self):
        for host in ('academic.test', 'converter.test', '127.0.0.1'):
            with self.subTest(host=host):
                response = self.client.get('/', HTTP_HOST=host)

                self.assertEqual(response.status_code, 200)
                self.assertTemplateUsed(response, 'index.html')
                self.assertContains(response, 'Revision Library')
                self.assertContains(response, 'Document Converter')
                self.assertContains(response, 'AI Assistant')

    def test_converter_route_opens_conversion_workspace(self):
        response = self.client.get('/converter/', HTTP_HOST='converter.test')

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'converter_tools.html')
        self.assertContains(response, 'Drag &amp; drop your document here')
        self.assertContains(response, 'Revision Library')
        self.assertContains(response, 'AI Assistant')
        self.assertContains(response, 'Scheme of Work')
        self.assertContains(response, 'Teaching Jobs')
        self.assertNotContains(response, 'Academic Hub')
        self.assertNotContains(response, 'Document Studio')
