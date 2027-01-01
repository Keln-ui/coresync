from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from pdf_converter import admin_views


@override_settings(
    ACADEMIC_HOST='academic.test',
    CONVERTER_HOST='converter.test',
    ALLOWED_HOSTS=['academic.test', 'converter.test', '127.0.0.1', 'revise.localhost'],
)
class AdminDashboardRoutingTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.staff_user = SimpleNamespace(is_authenticated=True, is_staff=True)

    @patch('pdf_converter.admin_views.render')
    def test_all_hosts_use_the_unified_admin_center(self, render):
        render.return_value = HttpResponse('unified admin center')

        for host in ('academic.test', 'converter.test', '127.0.0.1:8000'):
            with self.subTest(host=host):
                request = self.factory.get('/admin/dashboard/', HTTP_HOST=host)
                request.user = self.staff_user

                response = admin_views.admin_dashboard(request)

                self.assertEqual(response.content, b'unified admin center')
                render.assert_called_with(request, 'admin/unified_dashboard.html')

    @patch('pdf_converter.admin_views._academic_admin_dashboard')
    def test_academic_management_remains_available_from_admin_center(self, dashboard):
        dashboard.return_value = HttpResponse('academic operations')
        request = self.factory.get('/admin/dashboard/academic/')
        request.user = self.staff_user

        response = admin_views.admin_academic_dashboard(request)

        self.assertEqual(response.content, b'academic operations')
        dashboard.assert_called_once_with(request)

    @patch('pdf_converter.admin_views._converter_admin_dashboard')
    def test_document_management_remains_available_from_admin_center(self, dashboard):
        dashboard.return_value = HttpResponse('document operations')
        request = self.factory.get('/admin/dashboard/converter/')
        request.user = self.staff_user

        response = admin_views.admin_converter_dashboard(request)

        self.assertEqual(response.content, b'document operations')
        dashboard.assert_called_once_with(request)


@override_settings(ALLOWED_HOSTS=['revise.localhost'])
class AdminDashboardPageTests(TestCase):
    def test_dashboard_renders_unified_admin_center(self):
        staff_user = get_user_model().objects.create_user(
            username='dashboard-admin',
            password='test-password',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(
            '/admin/dashboard/',
            HTTP_HOST='revise.localhost',
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Admin Center')
        self.assertContains(response, 'Academic Operations')
        self.assertContains(response, 'Document Operations')

    def test_academic_operations_page_remains_available(self):
        staff_user = get_user_model().objects.create_user(
            username='academic-dashboard-admin',
            password='test-password',
            is_staff=True,
        )
        self.client.force_login(staff_user)

        response = self.client.get(
            '/admin/dashboard/academic/',
            HTTP_HOST='revise.localhost',
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Academic operations')
        self.assertContains(response, 'exam and marking-scheme builder')
        self.assertContains(response, 'No active KICD syllabus sources yet')
        self.assertContains(response, 'Add syllabus')
        self.assertContains(response, 'Scheme coverage')
        self.assertContains(response, f'href="{reverse("staff_resource_dashboard")}"')
        self.assertContains(response, 'Upload resources')
