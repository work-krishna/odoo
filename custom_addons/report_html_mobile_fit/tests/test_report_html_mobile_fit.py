import base64

from odoo.tests import HttpCase, tagged
from odoo.tools import file_open

# Run in the report page, which has no Odoo JS: plain checks, then the success signal.
CHECK_LAYOUT = """
    const rect = (selector) => document.querySelector(selector).getBoundingClientRect();
    const zoom = getComputedStyle(document.querySelector("#wrapwrap > main")).zoom;
    if (zoom !== "%(zoom)s") {
        throw new Error(`zoom is ${zoom}, expected %(zoom)s`);
    }
    // The painted extent of the shapes of an svg.
    const shapes = (selector) => {
        const rects = [...document.querySelectorAll(`${selector} rect`)].map((r) => r.getBoundingClientRect());
        return {
            left: Math.min(...rects.map((r) => r.left)),
            right: Math.max(...rects.map((r) => r.right)),
            bottom: Math.min(...rects.map((r) => r.bottom)),
        };
    };
    const company = rect(".o_folder_company_info");
    const header = rect(".header.o_folder_header");
    const tab = rect(".o_folder_adaptative_shape");
    const title = rect(".o_folder_title");
    const background = shapes(".o_folder_header_container > svg:first-child");
    const tabBackground = shapes(".o_folder_adaptative_shape > svg:first-child");
    const article = rect(".article");
    if (tab.top < company.bottom - 1) {
        throw new Error(`the title tab (top ${tab.top}) overlaps the company block (bottom ${company.bottom})`);
    }
    if (background.bottom < company.bottom - 1) {
        throw new Error("the header background is shorter than the company block");
    }
    if (article.top < tab.bottom - 1) {
        throw new Error(`the document (top ${article.top}) overlaps the title tab (bottom ${tab.bottom})`);
    }
    // Whether the body spans the window or is a centered container (the document
    // opened on its own rather than in the portal's frame).
    const pageWidth = document.documentElement.clientWidth;
    if (background.left > 1 || background.right < pageWidth - 1) {
        throw new Error(`the header background (${background.left} to ${background.right}) doesn't span the window (0 to ${pageWidth})`);
    }
    if (tabBackground.left > 1) {
        throw new Error(`the tab's background starts at ${tabBackground.left}, not at the window's edge`);
    }
    if (Math.abs(title.right - header.right) > 1) {
        throw new Error(`the title ends at ${title.right}, the document at ${header.right}`);
    }
    const angle = rect(".o_folder_angle_shape");
    if (angle.width < 80 * Number(zoom) - 1) {
        throw new Error(`the tab's angle is squeezed to ${angle.width} px`);
    }
    console.log("test successful");
"""


class FolderLayoutCommon(HttpCase):
    """The Folder layout with what made it overlap: the big logo, a tagline and an
    address of several lines."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        with file_open('web/static/img/odoo-icon-192x192.png', 'rb') as logo:
            cls.env.company.write({
                'logo': base64.b64encode(logo.read()),
                'external_report_layout_id': cls.env.ref('web.external_layout_folder').id,
                'report_header': '<p><strong>Best service assured! Best price assured!</strong></p>',
                'company_details': '<p><span class="h2-fs"><strong>Flagship Store</strong></span><br/>'
                                   'By Chaitanya Innovation<br/>Lalitpur-17, Bagmati 44600, Nepal</p>',
                'vat': '610435425',
            })

    def check_layout(self, zoom):
        # The sample invoice of the layout settings: it has a title, in the tab.
        self.browser_js(
            f'/report/html/web.preview_layout_report/{self.env.company.id}',
            CHECK_LAYOUT % {'zoom': zoom},
            login='admin',
        )


@tagged('post_install', '-at_install')
class TestReportHtmlPhone(FolderLayoutCommon):
    browser_size = '360x800'  # The narrowest common phone.

    def test_half_size_no_overlap(self):
        self.check_layout('0.5')


@tagged('post_install', '-at_install')
class TestReportHtmlSmallTablet(FolderLayoutCommon):
    browser_size = '700x900'

    def test_three_quarters_no_overlap(self):
        self.check_layout('0.75')


@tagged('post_install', '-at_install')
class TestReportHtmlDesktop(FolderLayoutCommon):
    browser_size = '1366x900'

    def test_full_size_no_overlap(self):
        self.check_layout('1')

    def test_pdf_header_unchanged(self):
        """The PDF's header (a page of its own for wkhtmltopdf) keeps core's layout: only
        the web view's body is `.o_body_html`."""
        report = self.env['ir.actions.report']
        content, _type = report._render_qweb_html(
            'web.action_report_externalpreview', self.env.company.ids, data={'report_type': 'pdf'},
        )
        _bodies, _ids, header, _footer, _args = report._prepare_html(content)
        self.assertIn('o_folder_header', header)
        self.assertIn('o_body_pdf', header)
        self.assertNotIn('o_body_html', header)
        self.assertNotIn('o_folder_bleed', header)
        self.assertIn('height="174"', header)
