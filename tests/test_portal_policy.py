import unittest
from abenext_connect import portal_policy as p


class PortalTests(unittest.TestCase):
    def setUp(self):
        self.c={"name":"c","enabled":1}
        self.co={"name":"co","customer":"c","configuration":"cfg","enabled":1}
        self.m={"name":"m","customer":"c","company_scope":"co","member":"alice","enabled":1}
        self.f={"name":"f","customer":"c","company_scope":"co","membership":"m","enabled":1,"allow_upload":1}
        self.r={"customer":"c","company_scope":"co","membership":"m","folder":"f","submitted_by":"alice"}

    def test_membership(self):
        self.assertTrue(p.member_allowed("alice",self.c,self.co,self.m,True))
        for actor in ("bob","Guest","Administrator"):
            self.assertFalse(p.member_allowed(actor,self.c,self.co,self.m,True))
        self.co["customer"]="other"
        self.assertFalse(p.member_allowed("alice",self.c,self.co,self.m,True))

    def test_folder(self):
        self.assertTrue(p.folder_allowed(self.f,self.c,self.co,self.m,upload=True))
        self.f["allow_upload"]=0
        self.assertFalse(p.folder_allowed(self.f,self.c,self.co,self.m,upload=True))
        self.assertTrue(p.folder_allowed(self.f,self.c,self.co,self.m))
        self.f["membership"]="other"
        self.assertFalse(p.folder_allowed(self.f,self.c,self.co,self.m))

    def test_receipts(self):
        self.assertTrue(p.receipt_allowed(self.r,"alice",self.c,self.co,self.m,self.f))
        self.assertFalse(p.receipt_allowed(self.r,"bob",self.c,self.co,self.m,self.f))
        self.f["enabled"]=0
        self.assertFalse(p.receipt_allowed(self.r,"alice",self.c,self.co,self.m,self.f))

    def test_validation(self):
        self.assertEqual(p.offset("25"),25)
        self.assertEqual(p.folder_name("Invoices"),"Invoices")
        for x in (-1,True,"-1","99999"):
            with self.assertRaises(ValueError):p.offset(x)
        with self.assertRaises(ValueError):p.folder_name("../secret")


    def test_dashboard_preserves_member_scope_and_recycled_document_denial(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"portal_api.py").read_text()
        js=(root/"public/connect/portal.js").read_text()
        html=(root/"www/connect-client.html").read_text()
        body=api.split("def dashboard(membership):",1)[1].split("def documents(",1)[0]
        self.assertIn("_context(membership,actor)",body)
        self.assertIn("c.permitted_original(row.name,actor)",body)
        self.assertIn('row.folder not in allowed',body)
        self.assertIn('"submitted_by":actor',body)
        self.assertIn('doc.get("library_recycled_at")',body)
        self.assertIn("limit_page_length=101",body)
        self.assertIn('clearDashboard();folder=null',js)
        self.assertIn('id="client-dashboard"',html)

    def test_dashboard_activity_navigation_uses_existing_scope_and_resets_inputs(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"portal_api.py").read_text()
        js=(root/"public/connect/portal.js").read_text()
        dashboard=api.split("def dashboard(membership):",1)[1].split("def documents(",1)[0]
        self.assertLess(dashboard.index("c.permitted_original(row.name,actor)"),dashboard.index('"grant":row.name'))
        self.assertIn('"folder":r.folder',dashboard)
        self.assertIn("if r.folder in allowed",dashboard)
        self.assertIn('folderButtons.has(row.folder)',js)
        self.assertIn('folderButtons.clear();resetFolderInputs()',js)
        self.assertIn('resetFolderInputs();folder=row',js)
        self.assertIn('el("client-file").value="";el("client-consent").checked=false',js)
        self.assertIn('base+"download?"+new URLSearchParams({grant})',js)

    def test_preview_reuses_authorized_download_and_upload_progress_has_distinct_processing(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"portal_api.py").read_text()
        js=(root/"public/connect/portal.js").read_text()
        html=(root/"www/connect-client.html").read_text()
        self.assertIn('"media_type":doc.media_type',api)
        self.assertIn("const link=downloadLink(row.grant)",js)
        self.assertIn('redirect:"error"',js)
        self.assertIn('node.setAttribute("sandbox","")',js)
        self.assertIn("URL.revokeObjectURL(previewURL)",js)
        self.assertIn('xhr.setRequestHeader("X-Frappe-CSRF-Token",app.dataset.csrf)',js)
        self.assertIn('xhr.upload.addEventListener("progress"',js)
        self.assertIn("Transfer complete (100%). Server processing",js)
        self.assertIn("Check submissions before retrying",js)
        self.assertIn('id="client-preview"',html)
        self.assertIn('id="client-upload-meter"',html)

    def test_batch_and_history_keep_existing_security_boundaries(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        intake=(root/"intelligence/portal_intake.py").read_text()
        api=(root/"portal_api.py").read_text()
        js=(root/"public/connect/portal.js").read_text()
        html=(root/"www/connect-client.html").read_text()
        self.assertIn('"duplicate":True',intake)
        self.assertIn('"duplicate":False',intake)
        self.assertLess(intake.index("row.submitted_by!=actor"),intake.index('"duplicate":True'))
        history=api.split("def submission_history(",1)[1]
        for expected in ("_context(membership,actor)","_folder(folder,customer,company,member)",'"submitted_by":actor','"configuration_revision":revision',"limit_page_length=PAGE+1"):
            self.assertIn(expected,history)
        self.assertIn("selected.length>5",js)
        self.assertIn("await sendUpload({...scope",js)
        self.assertIn("stop=true;continue",js)
        self.assertIn("result.duplicate===true",js)
        self.assertIn('id="client-file" multiple',html)
        self.assertIn('id="client-batch-summary"',html)

    def test_request_validation_and_terminal_states(self):
        self.assertEqual(p.request_title(" Bank statement "),"Bank statement")
        for invalid in ("","x"*141,"bad\nname",None):
            with self.assertRaises(ValueError):p.request_title(invalid)
        self.assertEqual(p.request_transition("Open","Completed"),"Completed")
        self.assertEqual(p.request_transition("Open","Cancelled"),"Cancelled")
        for current,target in (("Completed","Open"),("Cancelled","Completed"),("Open","Received")):
            with self.assertRaises(ValueError):p.request_transition(current,target)

    def test_portal_activity_and_admin_monitor_boundaries(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"portal_api.py").read_text().split("def activity(",1)[1]
        admin=(root/"portal_admin.py").read_text()
        self.assertIn("_context(membership,actor)",api)
        self.assertIn('intake_scope["submitted_by"]=intake_scope.pop("recipient")',api)
        self.assertIn('list(allowed)',api)
        self.assertIn("policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict(),upload=True)",admin)
        for fn in ("create_request","requests","close_request","monitor_submissions"):
            self.assertIn("probe._admin()",admin.split("def "+fn+"(",1)[1].split("def ",1)[0])
        self.assertIn('"configuration_revision":str(',admin)
        self.assertIn("policy.request_transition",admin)

    def test_due_and_export_safety(self):
        self.assertEqual(p.due_date("2026-12-09"),"2026-12-09")
        self.assertEqual(p.due_date(""),"")
        for value in ("2026-02-30","20261209",42):
            with self.assertRaises(ValueError):p.due_date(value)
        self.assertTrue(p.overdue("Open","2026-12-08","2026-12-09"))
        self.assertFalse(p.overdue("Open","2026-12-09","2026-12-09"))
        self.assertFalse(p.overdue("Completed","2026-12-08","2026-12-09"))
        self.assertEqual(p.export_cell(" =1+1"),"' =1+1")
        self.assertEqual(p.export_cell("invoice.pdf"),"invoice.pdf")
        self.assertEqual(p.export_cell(12),12)
        self.assertIn("due 2026-12-09",p.reminder_text("Bank statement","2026-12-09","Email"))
        with self.assertRaises(ValueError):p.reminder_text("Test","","SMS")

    def test_portal_branding_and_category_validation(self):
        self.assertEqual(p.category(" Invoices "),"Invoices")
        self.assertEqual(p.category(""),"General")
        self.assertEqual(p.branding("My portal","Welcome","Teal")["portal_accent"],"Teal")
        for invalid in ("#fff","url(evil)",""):
            with self.assertRaises(ValueError):p.branding("Title","Hello",invalid)
        with self.assertRaises(ValueError):p.category("a"*81)
        with self.assertRaises(ValueError):p.branding("Bad\nname","","Abenext")
        self.assertIn("existing authorized account",p.welcome_draft("Customer","Company"))

    def test_dashboard_statistics_follow_grant_authorization(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/"abenext_connect"
        api=(root/"portal_api.py").read_text().split("def dashboard(membership):",1)[1].split("def documents(",1)[0]
        self.assertLess(api.index("c.permitted_original(row.name,actor)"),api.index('by_folder[row.folder or ""]["count"]+=1'))
        self.assertLess(api.index('doc.get("library_recycled_at")'),api.index("shared+=1"))
        admin=(root/"portal_admin.py").read_text()
        for fn in ("branding_settings","save_branding","onboarding","welcome_invitation"):
            self.assertIn("probe._admin()",admin.split("def "+fn+"(",1)[1].split("def ",1)[0])
        self.assertIn('"sent":False,"account_created":False',admin)

    def test_legacy_history_respects_current_revision(self):
        from pathlib import Path
        api=(Path(__file__).resolve().parents[1]/"abenext_connect/portal_api.py").read_text()
        for fn in ("intake_status","submissions","submission_history"):
            body=api.split("def "+fn+"(",1)[1].split("def ",1)[0]
            self.assertIn("_context(membership,actor)",body)
            self.assertIn("_folder(folder,customer,company,member)",body)
            self.assertIn('"submitted_by":actor',body)
            self.assertIn('"configuration_revision":revision',body)
