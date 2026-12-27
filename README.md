# STRUCTURA — Day 52 financial delivery

[![Watch the demo](media/poster.jpg)](media/demo.mp4)

▶ **[Watch the demo video](media/demo.mp4)**

Open financial_model.xlsx (35 tabs), financial_validation.xlsx (934 cases, app actual/pass-fail blank), data_dictionary.xlsx, business_requirements.docx. Read methodology, assumptions, accounting, technical handoff and verification. CSVs are reference outputs with CREDIX synthetic inputs under source/. The workbook provides a live base waterfall from aggregated asset cashflow snapshots and a loan-level formula example; stress and Monte Carlo reference snapshots must be regenerated after input changes. Run python reference.py from any directory (source defaults to bundled files) with NumPy/pandas/SciPy. Then python build_tables.py generates workbook tables; workbook authoring script depends on installed @oai/artifact-tool. Do not infer application certification from reference checks.
