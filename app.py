# app.py
import tempfile
from pathlib import Path
import streamlit as st
import pandas as pd

from config.settings import ALLOWED_ARTIFACT_EXTENSIONS
from db.session import SessionLocal, init_db
from services import project_service, component_service
from storage.vault import VaultError, verify_file_integrity
from engines.cad.step_parser import parse_step_file, STEPParseError
from engines.cad.similarity import rank_matches

# Initialize database tables once on startup
init_db()

st.set_page_config(
    page_title="EngDesign Platform",
    page_icon="⚙️",
    layout="wide",
)

st.sidebar.title("⚙️ EngDesign Platform")
st.sidebar.caption("Phase 2 — CAD Geometry & Similarity")

'''page = st.sidebar.radio(
    "Navigation",
    ["Dashboard", "Projects", "Component Library", "Upload Component", "Similarity Search"],
)'''
from engines.mfg.process_compare import compare_processes
from services.bom_service import build_bom_tree_rows
from services import analytics_service



PAGES = ["Dashboard", "Projects", "Component Library", "Upload Component", "Similarity Search"]

if "active_page" not in st.session_state:
    st.session_state["active_page"] = "Dashboard"
if "mfg_component_id" not in st.session_state:
    st.session_state["mfg_component_id"] = None

sidebar_index = PAGES.index(st.session_state["active_page"]) if st.session_state["active_page"] in PAGES else 1
selected_sidebar_page = st.sidebar.radio("Navigation", PAGES, index=sidebar_index)

# Only override "Manufacture" if the user clicks a different tab in the sidebar
if st.session_state["active_page"] != "Manufacture" or selected_sidebar_page != PAGES[1]:
    st.session_state["active_page"] = selected_sidebar_page

page = st.session_state["active_page"]




def get_db():
    return SessionLocal()


# ------------------------------------------------------------------
# 1. DASHBOARD
# ------------------------------------------------------------------
if page == "Dashboard":
    st.title("Engineering Design Reuse & Optimisation Platform")
    st.write("Centralized projects, immutable SHA-256 file vault, and automatic OpenCascade CAD geometry extraction.")
    with get_db() as db:
        projects = project_service.list_projects(db)
        components = component_service.list_components(db)
        total_artifacts = sum(
            len(rev.artifacts)
            for comp in components
            for rev in comp.revisions
        )
        kpis = analytics_service.compute_reuse_kpis(projects)
        mat_data = analytics_service.compute_material_breakdown(components)

    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Active Projects", len(projects))
    col2.metric("Components in Library", len(components))
    col3.metric("Stored Artifacts", total_artifacts)
    col4.metric("Reuse Rate", f"{kpis['reuse_rate_pct']}%")
    col5.metric("Est. Eng Hours Saved", f"{kpis['est_hours_saved']} hrs")


    ch1, ch2 = st.columns(2)
    with ch1:
        st.subheader("Library Material Breakdown")
        if mat_data:
            mat_df = pd.DataFrame(mat_data).set_index("Material")
            st.bar_chart(mat_df)
        else:
            st.info("No material data yet.")

    with ch2:
        st.subheader("Component Usage Split (All Projects)")
        if kpis["total_links"] > 0:
            usage_df = pd.DataFrame({
                "Usage Type": ["REUSED", "MODIFIED", "ORIGINAL"],
                "Count": [kpis["reused_links"], kpis["modified_links"], kpis["original_links"]],
            }).set_index("Usage Type")
            st.bar_chart(usage_df)
        else:
            st.info("Link components to projects to see reuse vs. new part breakdown.")


    st.subheader("Recent Components")
    if not components:
        st.info("No components yet. Go to **Upload Component** in the sidebar to add your first STEP file or sketch.")
    else:
        rows = []
        for c in components[:10]:
            latest = c.revisions[-1] if c.revisions else None
            rows.append({
                "Code": c.component_code,
                "Name": c.name,
                "Part Number": c.part_number or "—",
                "Revision": latest.revision_code if latest else "—",
                "Material": latest.material_name if latest else "—",
                "Status": latest.approval_status.value if latest else "—",
                "Files": len(latest.artifacts) if latest else 0,
                "CAD Parsed": "✅" if (latest and latest.geometry_features) else "—",
            })
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        st.download_button(
            label="⬇️ Export Recent Components (CSV)",
            data=pd.DataFrame(rows).to_csv(index=False).encode("utf-8"),
            file_name="component_library_export.csv",
            mime="text/csv",
        )



# ------------------------------------------------------------------
# 2. PROJECTS
# ------------------------------------------------------------------
elif page == "Projects":
    st.title("Projects")

    with st.expander("➕ Create New Project", expanded=True):
        with st.form("create_project_form", clear_on_submit=True):
            col1, col2 = st.columns([1, 2])
            project_code = col1.text_input("Project Code *", placeholder="e.g., PRJ-2027-01")
            project_name = col2.text_input("Project Name *", placeholder="e.g., Chassis Bracket Redesign")
            project_desc = st.text_area("Description", placeholder="Scope, assembly context, or notes...")
            submitted = st.form_submit_button("Create Project", type="primary")

            if submitted:
                if not project_code.strip() or not project_name.strip():
                    st.error("Project Code and Project Name are required.")
                else:
                    try:
                        with get_db() as db:
                            proj = project_service.create_project(
                                db,
                                project_code=project_code,
                                name=project_name,
                                description=project_desc,
                            )
                        st.success(f"Created project **{proj.project_code} — {proj.name}**")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))

    st.subheader("Existing Projects")
    with get_db() as db:
        projects = project_service.list_projects(db)
        if not projects:
            st.info("No projects created yet.")
        else:
            rows = [{
                "Code": p.project_code,
                "Name": p.name,
                "Status": p.status.value,
                "Components Linked": len(p.component_links),
                "Created": p.created_at.strftime("%Y-%m-%d %H:%M"),
            } for p in projects]
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
            st.subheader("Project Component Links")
            for p in projects:
                if p.component_links:
                    with st.expander(f"{p.project_code} — {p.name} ({len(p.component_links)} link(s))"):
                        link_rows = [{
                            "Component Code": link.revision.component.component_code,
                            "Name": link.revision.component.name,
                            "Rev": link.revision.revision_code,
                            "Qty": link.quantity,
                            "Usage Type": link.usage_type.value.upper(),
                            "Status": link.status_at_assignment,
                        } for link in p.component_links]
                        st.dataframe(pd.DataFrame(link_rows), width="stretch", hide_index=True)
                        # --- Phase 4: Assembly Genealogy & BOM Tree ---
                        bom_rows, tot_mass, tot_cost = build_bom_tree_rows(p.component_links)
                        b1, b2, b3 = st.columns(3)
                        b1.metric("BOM Line Items", len(bom_rows))
                        b2.metric("Rolled-Up Mass", f"{tot_mass:.3f} kg")
                        b3.metric("Est. Rolled-Up Cost (Qty 100 base)", f"${tot_cost:,.2f}")
                        st.dataframe(pd.DataFrame(bom_rows), width="stretch", hide_index=True)
                        st.download_button(
                            label=f"⬇️ Export {p.project_code} BOM (CSV)",
                            data=pd.DataFrame(bom_rows).to_csv(index=False).encode("utf-8"),
                            file_name=f"{p.project_code}_BOM.csv",
                            mime="text/csv",
                            key=f"export_bom_{p.id}",
                        )

                        with st.expander("🔗 Organize Hierarchy (Assign Parent Assembly)"):
                            link_labels = {
                                f"#{lnk.id} — {lnk.revision.component.component_code} ({lnk.revision.component.name})": lnk.id
                                for lnk in p.component_links
                            }
                            hc1, hc2, hc3 = st.columns([2, 2, 1])
                            child_lbl = hc1.selectbox("Child Component", list(link_labels.keys()), key=f"bom_c_{p.id}")
                            parent_opts = {"— Top Level (Root) —": None, **link_labels}
                            parent_lbl = hc2.selectbox("Parent Assembly", list(parent_opts.keys()), key=f"bom_p_{p.id}")
                            if hc3.button("Save Link", key=f"bom_save_{p.id}"):
                                child_id = link_labels[child_lbl]
                                parent_id = parent_opts[parent_lbl]
                                if child_id == parent_id:
                                    st.error("A component cannot be its own parent.")
                                else:
                                    with get_db() as db_upd:
                                        from db.models.genealogy import ProjectComponent
                                        row = db_upd.get(ProjectComponent, child_id)
                                        if row:
                                            row.parent_link_id = parent_id
                                            db_upd.commit()
                                    st.success("Updated BOM hierarchy.")
                                    st.rerun()

            st.markdown("---")
            with st.expander("📋 Project Requirements Checklist (Auto-Match Against Library)", expanded=False):
                proj_select_map = {f"{p.project_code} — {p.name}": p.id for p in projects}
                selected_req_proj = st.selectbox("Select Project to Manage Requirements", list(proj_select_map.keys()))
                active_pid = proj_select_map[selected_req_proj]

                with st.form("add_requirement_form", clear_on_submit=True):
                    rc1, rc2, rc3, rc4 = st.columns([2, 1.5, 1.5, 1])
                    req_name = rc1.text_input("Component Name *", placeholder="e.g., Helical Gear")
                    req_code = rc2.text_input("Component Code", placeholder="e.g., GR-002")
                    req_pn = rc3.text_input("Part Number", placeholder="e.g., HG-MOD2-Z24")
                    req_qty = rc4.number_input("Qty", min_value=1, value=1, step=1)
                    add_req_btn = st.form_submit_button("Add to Required List", type="primary")

                    if add_req_btn:
                        if not req_name.strip():
                            st.error("Component Name is required.")
                        else:
                            with get_db() as db:
                                project_service.add_requirement(
                                    db,
                                    project_id=active_pid,
                                    name=req_name,
                                    component_code=req_code or None,
                                    part_number=req_pn or None,
                                    quantity=int(req_qty),
                                )
                            st.success(f"Added **{req_name}** to {selected_req_proj}.")
                            st.rerun()

                with get_db() as db:
                    matched_items = project_service.match_project_requirements(db, active_pid)

                    if not matched_items:
                        st.info("No required components listed for this project yet.")
                    else:
                        from pathlib import Path
                        from config.settings import VAULT_DIR
                        from db.models.genealogy import ProjectRequirement

                        for item in matched_items:
                            r = item["req"]
                            comp = item["matched_component"]
                            if comp:
                                latest = comp.revisions[-1] if comp.revisions else None
                                st.markdown(
                                    f"**✅ MATCHED — {r.name} (Qty: {r.quantity}) → "
                                    f"{comp.component_code} Rev {latest.revision_code if latest else '—'}**"
                                )
                                st.write(f"**Library Part:** {comp.component_code} — {comp.name} | **Part No:** {comp.part_number or '—'}")
                                if latest and latest.artifacts:
                                    for a in latest.artifacts:
                                        file_path = Path(VAULT_DIR) / a.storage_rel_path
                                        if file_path.exists():
                                            st.download_button(
                                                label=f"⬇️ Download {a.original_filename}",
                                                data=file_path.read_bytes(),
                                                file_name=a.original_filename,
                                                key=f"dl_{r.id}_{a.id}",
                                            )
                                c_btn1, c_btn2, c_btn3 = st.columns(3)
                                if latest and c_btn1.button(f"Link {comp.component_code} as REUSED", key=f"link_{r.id}"):
                                    with get_db() as db_lnk:
                                        component_service.link_revision_to_project(
                                            db=db_lnk,
                                            project_id=active_pid,
                                            revision_id=latest.id,
                                            quantity=r.quantity,
                                        )
                                    st.success(f"Linked {comp.component_code} as REUSED.")
                                if latest and latest.geometry_features:
                                    if c_btn2.button(f"🏭 Manufacture {comp.component_code}", key=f"mfg_btn_{r.id}", type="primary"):
                                        st.session_state["mfg_component_id"] = comp.id
                                        st.session_state["active_page"] = "Manufacture"
                                        st.rerun()
                                if c_btn3.button("🗑️ Remove", key=f"del_req_{r.id}"):
                                    with get_db() as db_del:
                                        req_row = db_del.get(ProjectRequirement, r.id)
                                        if req_row:
                                            db_del.delete(req_row)
                                            db_del.commit()
                                    st.rerun()
                                st.divider()
                            else:
                                st.warning(
                                    f"❌ **NOT FOUND — Needs Modeling:** {r.name} "
                                    f"(Code: `{r.component_code or '—'}`, PN: `{r.part_number or '—'}`, Qty: {r.quantity}) "
                                    f"— *Go to **Upload Component** to add the component to library.*"
                                )
                                if st.button(f"🗑️ Remove {r.name}", key=f"del_req_{r.id}"):
                                    with get_db() as db_del:
                                        req_row = db_del.get(ProjectRequirement, r.id)
                                        if req_row:
                                            db_del.delete(req_row)
                                            db_del.commit()
                                    st.rerun()
                

# ------------------------------------------------------------------
# 3. UPLOAD COMPONENT
# ------------------------------------------------------------------
# ------------------------------------------------------------------
# 3. UPLOAD COMPONENT
# ------------------------------------------------------------------
elif page == "Upload Component":
    st.title("Upload Component")
    st.caption(
        "Supported formats: "
        + ", ".join(sorted(ALLOWED_ARTIFACT_EXTENSIONS.keys()))
    )

    with get_db() as db:
        projects = project_service.list_projects(db)
        project_options = {"— None (Library Only) —": None}
        for p in projects:
            project_options[f"{p.project_code} — {p.name}"] = p.id

    with st.form("upload_component_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        component_code = c1.text_input("Component Code *", placeholder="e.g., GR-002")
        name = c2.text_input("Component Name *", placeholder="e.g., Helical Gear")
        part_number = c3.text_input("Part Number", placeholder="e.g., HG-MOD2-Z24")

        c4, c5, c6 = st.columns(3)
        category = c4.text_input("Category", placeholder="e.g., Gear, Bracket, Housing")
        material_name = c5.text_input("Material", placeholder="e.g., AISI 4140 Alloy Steel")
        revision_code = c6.text_input("Initial Revision", value="01")

        st.markdown("**Overall Dimensions & Weight** *(Leave at 0.00 to auto-extract bounding box from STEP)*")
        d1, d2, d3, d4 = st.columns(4)
        length_mm = d1.number_input("Length (mm)", min_value=0.0, value=0.0, step=1.0)
        width_mm = d2.number_input("Width (mm)", min_value=0.0, value=0.0, step=1.0)
        height_mm = d3.number_input("Height (mm)", min_value=0.0, value=0.0, step=1.0)
        weight_kg = d4.number_input("Weight (kg)", min_value=0.0, value=0.0, step=0.01, format="%.3f")

        p1, p2 = st.columns([2, 1])
        selected_project_label = p1.selectbox("Assign to Project", list(project_options.keys()))
        quantity = p2.number_input("Quantity in Project", min_value=1, value=1, step=1)

        description = st.text_area("Description / Engineering Notes")

        uploaded_files = st.file_uploader(
            "Upload CAD Models, Sketches, Drawings, or BOMs *",
            accept_multiple_files=True,
            type=[ext.lstrip(".") for ext in ALLOWED_ARTIFACT_EXTENSIONS.keys()],
        )

        submitted = st.form_submit_button("Save Component to Vault", type="primary")

        if submitted:
            if not component_code.strip() or not name.strip():
                st.error("Component Code and Component Name are required.")
            elif not uploaded_files:
                st.error("Please upload at least one file (STEP, STL, DXF, PDF, image sketch, or Excel).")
            else:
                file_payloads = [(f.name, f.getvalue()) for f in uploaded_files]
                try:
                    with get_db() as db:
                        rev = component_service.create_component_with_artifacts(
                            db=db,
                            component_code=component_code,
                            name=name,
                            uploaded_files=file_payloads,
                            part_number=part_number or None,
                            category=category or None,
                            description=description or None,
                            material_name=material_name or None,
                            length_mm=length_mm if length_mm > 0 else None,
                            width_mm=width_mm if width_mm > 0 else None,
                            height_mm=height_mm if height_mm > 0 else None,
                            weight_kg=weight_kg if weight_kg > 0 else None,
                            revision_code=revision_code or "01",
                            project_id=project_options[selected_project_label],
                            quantity=int(quantity),
                        )
                    st.success(
                        f"Saved **{component_code.upper()} Rev {rev.revision_code}** "
                        f"with {len(file_payloads)} file(s) verified in the SHA-256 vault."
                    )
                except (ValueError, VaultError) as e:
                    st.error(str(e))

# ------------------------------------------------------------------
# 4. COMPONENT LIBRARY
# ------------------------------------------------------------------
elif page == "Component Library":
    st.title("Component Library")

    s1, s2 = st.columns([2, 1])
    search_q = s1.text_input("Search by code, name, part number, or description", placeholder="e.g., GR-001 or gear")
    mat_filter = s2.text_input("Filter by material", placeholder="e.g., 4140 or Al 6061")

    with get_db() as db:
        components = component_service.list_components(
            db, search_query=search_q, material_filter=mat_filter
        )

    if not components:
        st.info("No matching components found.")
    else:
        for comp in components:
            latest = comp.revisions[-1] if comp.revisions else None
            header = f"{comp.component_code} — {comp.name}"
            if latest:
                header += f"  |  Rev {latest.revision_code}  |  {latest.approval_status.value.upper()}"

            with st.expander(header):
                col_a, col_b = st.columns(2)
                with col_a:
                    st.markdown(f"**Part Number:** {comp.part_number or '—'}")
                    st.markdown(f"**Category:** {comp.category or '—'}")
                    st.markdown(f"**Description:** {comp.description or '—'}")
                with col_b:
                    if latest:
                        st.markdown(f"**Material:** {latest.material_name or '—'}")
                        dims = f"{latest.length_mm or '—'} × {latest.width_mm or '—'} × {latest.height_mm or '—'} mm"
                        st.markdown(f"**Dimensions ({latest.dimensions_source.value}):** {dims}")
                        st.markdown(f"**Weight ({latest.weight_source.value}):** {latest.weight_kg or '—'} kg")

                if latest and latest.geometry_features:
                    g = latest.geometry_features
                    st.markdown("**Extracted 3D CAD Geometry (OpenCascade)**")
                    g1, g2, g3, g4 = st.columns(4)
                    g1.metric("Volume", f"{g.volume_mm3:,.1f} mm³")
                    g2.metric("Surface Area", f"{g.surface_area_mm2:,.1f} mm²")
                    g3.metric("Faces / Edges", f"{g.face_count} / {g.edge_count}")
                    g4.metric("Cyl. / Planar Faces", f"{g.cylindrical_face_count} / {g.planar_face_count}")
                    st.caption(
                        f"Sorted BBox (mm): {g.sorted_bbox_mm}  |  "
                        f"Valid Solid: {'✅ Yes' if g.is_valid_solid else '⚠️ No'}"
                    )
                    if g.warnings:
                        for w in g.warnings:
                            st.warning(w)

                if latest and latest.artifacts:
                    st.markdown("**Stored Artifacts (SHA-256 Vault)**")
                    art_rows = []
                    for a in latest.artifacts:
                        ok = verify_file_integrity(a.storage_rel_path, a.sha256_hash)
                        art_rows.append({
                            "Filename": a.original_filename,
                            "Type": a.artifact_type.value,
                            "Size (KB)": round(a.file_size_bytes / 1024, 2),
                            "SHA-256 (prefix)": a.sha256_hash[:12] + "...",
                            "Integrity": "✅ Verified" if ok else "❌ Missing/Corrupted",
                        })
                    st.dataframe(pd.DataFrame(art_rows), width="stretch", hide_index=True)


# ------------------------------------------------------------------
# 5. SIMILARITY SEARCH
# ------------------------------------------------------------------
elif page == "Similarity Search":
    st.title("Geometric Similarity Search")
    st.write(
        "Upload a `.step` / `.stp` file to compare its 3D geometry (volume, sorted bounding box, "
        "surface area, inertia moments, and topology) against your saved library—even if renamed or rotated."
    )

    query_file = st.file_uploader("Upload Query STEP File", type=["step", "stp"])
    min_score = st.slider("Minimum Similarity Threshold (%)", min_value=0, max_value=100, value=0, step=5)

    if query_file is not None:
        with tempfile.NamedTemporaryFile(suffix=Path(query_file.name).suffix, delete=False) as tmp:
            tmp.write(query_file.getvalue())
            tmp_path = Path(tmp.name)

        try:
            query_geom = parse_step_file(tmp_path).to_dict()
        except STEPParseError as e:
            st.error(f"Could not parse STEP file: {e}")
            query_geom = None
        finally:
            tmp_path.unlink(missing_ok=True)

        if query_geom is not None:
            st.subheader("Query Part Geometry")
            q1, q2, q3, q4 = st.columns(4)
            q1.metric("Volume", f"{query_geom['volume_mm3']:,.1f} mm³")
            q2.metric("Surface Area", f"{query_geom['surface_area_mm2']:,.1f} mm²")
            q3.metric("Sorted BBox", f"{query_geom['sorted_bbox_mm']}")
            q4.metric("Faces", f"{query_geom['face_count']}")

            with get_db() as db:
                components = component_service.list_components(db)
                candidates = []
                for c in components:
                    latest = c.revisions[-1] if c.revisions else None
                    if latest and latest.geometry_features:
                        g = latest.geometry_features
                        meta = {
                            "revision_id": latest.id,
                            "code": c.component_code,
                            "name": c.name,
                            "rev": latest.revision_code,
                            "material": latest.material_name or "—",
                        }
                        geom_dict = {
                            "volume_mm3": g.volume_mm3,
                            "surface_area_mm2": g.surface_area_mm2,
                            "sorted_bbox_mm": g.sorted_bbox_mm,
                            "principal_moments": g.principal_moments,
                            "face_count": g.face_count,
                            "cylindrical_face_count": g.cylindrical_face_count,
                            "planar_face_count": g.planar_face_count,
                        }
                        candidates.append((meta, geom_dict))

            st.subheader("Ranked Library Matches")
            if not candidates:
                st.info("No CAD-parsed components in the library yet. Upload a `.step` file under **Upload Component** first.")
            else:
                matches = rank_matches(query_geom, candidates, min_score=float(min_score))
                if not matches:
                    st.warning("No components met the minimum similarity threshold.")
                else:
                    rows = [{
                        "Code": meta["code"],
                        "Name": meta["name"],
                        "Rev": meta["rev"],
                        "Material": meta["material"],
                        "Overall (%)": bd.overall_score,
                        "Match Level": bd.match_label,
                        "Vol (%)": bd.volume_score,
                        "BBox (%)": bd.bbox_score,
                        "Area (%)": bd.surface_area_score,
                        "Inertia (%)": bd.inertia_score,
                        "Topo (%)": bd.topology_score,
                    } for meta, bd in matches]
                    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
                    st.markdown("---")
                    st.subheader("Reuse a Matched Component in a Project")
                    with get_db() as db:
                        projects = project_service.list_projects(db)

                    if not projects:
                        st.info("Create a project in the **Projects** tab first to reuse a matched component.")
                    else:
                        match_options = {
                            f"{m['code']} — {m['name']} (Rev {m['rev']}) [{bd.overall_score}% match]": m["revision_id"]
                            for m, bd in matches
                        }
                        proj_options = {
                            f"{p.project_code} — {p.name}": p.id
                            for p in projects
                        }
                        with st.form("reuse_match_form"):
                            r1, r2, r3 = st.columns([2, 2, 1])
                            chosen_match = r1.selectbox("Component to Reuse", list(match_options.keys()))
                            chosen_proj = r2.selectbox("Target Project", list(proj_options.keys()))
                            reuse_qty = r3.number_input("Quantity", min_value=1, value=1, step=1)
                            reuse_btn = st.form_submit_button("Link as Reused Part", type="primary")

                            if reuse_btn:
                                try:
                                    with get_db() as db:
                                        component_service.link_revision_to_project(
                                            db=db,
                                            project_id=proj_options[chosen_proj],
                                            revision_id=match_options[chosen_match],
                                            quantity=int(reuse_qty),
                                        )
                                    st.success(
                                        f"Linked **{chosen_match}** to **{chosen_proj}** "
                                        f"(qty {int(reuse_qty)}, marked as **reused**)."
                                    )
                                except ValueError as e:
                                    st.error(str(e))
# ------------------------------------------------------------------
# 6. MANUFACTURE (Best-Process Recommendation & Full Comparison)
# ------------------------------------------------------------------


elif page == "Manufacture":
    if st.button("← Back to Projects"):
        st.session_state["active_page"] = "Projects"
        st.rerun()
    st.title("Manufacturing Process Analysis")
    st.write("Select any CAD-parsed component to see the recommended manufacturing route and full trade-off comparison.")

    with get_db() as db:
        components = component_service.list_components(db)
        parsed_comps = [
            c for c in components
            if c.revisions and c.revisions[-1].geometry_features
        ]

        if not parsed_comps:
            st.info("No CAD-parsed components yet. Upload a `.step` file first under **Upload Component**.")
        else:
            comp_map = {f"{c.component_code} — {c.name}": c for c in parsed_comps}
            labels = list(comp_map.keys())

            default_idx = 0
            if st.session_state.get("mfg_component_id") is not None:
                for i, c in enumerate(parsed_comps):
                    if c.id == st.session_state["mfg_component_id"]:
                        default_idx = i
                        break

            c1, c2 = st.columns([2, 1])
            chosen_label = c1.selectbox("Component to Analyze", labels, index=default_idx)
            batch_qty = c2.number_input("Target Batch Quantity", min_value=1, value=100, step=10)

            comp = comp_map[chosen_label]
            st.session_state["mfg_component_id"] = comp.id
            latest = comp.revisions[-1]
            g = latest.geometry_features

            st.caption(
                f"**Material:** {latest.material_name or 'Default Steel (assumed)'}  |  "
                f"**Volume:** {g.volume_mm3:,.1f} mm³  |  "
                f"**Surface Area:** {g.surface_area_mm2:,.1f} mm²  |  "
                f"**Faces:** {g.face_count}"
            )

            geom_dict = {
                "volume_mm3": g.volume_mm3,
                "surface_area_mm2": g.surface_area_mm2,
                "sorted_bbox_mm": g.sorted_bbox_mm,
                "face_count": g.face_count,
            }
            estimates = compare_processes(
                geom_dict,
                material_name=latest.material_name,
                batch_qty=int(batch_qty),
            )

            feasible = [e for e in estimates if e.feasible]
            if feasible:
                best = min(feasible, key=lambda e: e.total_unit_cost_usd)
                st.success(
                    f"**Recommended (Lowest Unit Cost for Qty {int(batch_qty)}): {best.process}** — "
                    f"**${best.total_unit_cost_usd:.2f}/unit** (${best.total_batch_cost_usd:,.2f} batch total)  |  "
                    f"Utilization: **{best.material_utilization_pct}%**  |  Lead Time: **{best.lead_time_range}**"
                )
                st.caption(f"*{best.tradeoff_note}*")

            st.subheader("Full Process Comparison Matrix")
            mfg_rows = [{
                "Process": e.process,
                "Category": e.category,
                "Feasible": "✅ Yes" if e.feasible else "❌ No",
                "Tooling ($)": e.tooling_cost_usd,
                "Unit Cost ($)": e.total_unit_cost_usd if e.feasible else "—",
                "Batch Cost ($)": e.total_batch_cost_usd if e.feasible else "—",
                "Util (%)": e.material_utilization_pct if e.feasible else "—",
                "Lead Time": e.lead_time_range,
                "Tolerance": e.tolerance_band,
                "Trade-off / Note": e.feasibility_note if not e.feasible else e.tradeoff_note,
            } for e in estimates]
            st.dataframe(pd.DataFrame(mfg_rows), width="stretch", hide_index=True)

