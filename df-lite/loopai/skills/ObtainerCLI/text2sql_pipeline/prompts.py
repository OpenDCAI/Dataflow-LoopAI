from __future__ import annotations

from dataflow.core.prompt import DIYPromptABC


def canonical_prompt(schema: str, question: str, evidence: str, values=None, answer_fields=None) -> str:
    from .metadata import task_categories
    import json
    relevant = task_categories(values or {},question,evidence)
    if relevant:
        schema += '\nObserved complete category sets relevant to this task:\n'+json.dumps(relevant,ensure_ascii=False)
    format_line = ('Required answer fields, in order: '+json.dumps(answer_fields,ensure_ascii=False)+'\n'
                   if answer_fields else '')
    return (f'Database schema:\n{schema}\n\nQuestion: {question}\nEvidence: {evidence}\n\n'+format_line+
            'Return one executable SQLite query in a single SQL code block. '
            'Return exactly the requested answer columns, in the order requested. '
            'Quote identifiers that are reserved words or contain spaces. '
            'Keep the reasoning concise, complete, and specific to this database question. '
            'Ground factual assertions in the supplied context.')


class SeedSQLPrompt(DIYPromptABC):
    def __init__(self, seeds):
        super().__init__()
        self.seeds = iter(seeds)

    def build_prompt(self, insert_statements, create_statements, db_engine):
        seed = next(self.seeds)
        from .metadata import draft_context
        from .serving import tokenizer
        level = seed['target_difficulty']
        requirement = {
            'simple': 'One grounded retrieval or aggregate with a real value filter and at most one join. No subquery or window function; prefer 1-2 answer columns.',
            'moderate': 'Combine two meaningful reasoning operations: for example join plus aggregation, a group-specific comparison, or an existence restriction. Keep the final projection to one requested name or one name plus one metric.',
            'challenging': 'Use a meaningful nested or correlated comparison, NOT EXISTS/EXCEPT absence or all-condition analysis, or a comparison across pre-aggregated groups. Prefer one requested name as the final output; difficulty should come from reasoning, not a long list of output columns.',
        }[level]
        family = seed.get('query_family','any')
        family_rule = ('Retrieve individual entity records; do not use aggregate functions, GROUP BY, or HAVING. '
                       'Use grounded filters and meaningful relationships. For moderate difficulty, use two '
                       'relationships or a nested existence condition; do not pad the query with irrelevant joins.'
                       if family=='retrieval' else 'Choose the operations required by the information need; aggregation is optional.')
        prompt = (f'Create one new read-only SQLite query representing a realistic information need.\n'
                  f'Capability: {seed["objective"]}\nDifficulty: {level}. {requirement}\n'
                  f'Query family: {family}. {family_rule}\n'
                  f'Additional information-need constraint: {seed.get("generation_requirement", "Use a varied realistic information need.")}\n'
                  'Use the schema and observed values. Prefer useful, nonempty results and 1-3 answer columns. '
                  'Entity lists must not repeat the same entity because a catalog has multiple observations; '
                  'distinguish entity identity from record identity and use the appropriate distinct projection. '
                  'Preserve the intended statistical grain: do not average overlapping year/gender/race cohorts. '
                  'For rates, distinguish an unweighted institution mean from a reported pooled sector rate; '
                  'For averages of per-entity totals, include zero-total entities unless the requested cohort explicitly excludes them. '
                  'For calendar dates stored with times, normalize the day boundary; do not compare raw timestamps to date-only strings. '
                  'reported cohort tables need explicit year and demographic scope. '
                  'Do not average a single observation per primary key; use aggregates only over meaningful groups. '
                  'Do not add an arbitrary LIMIT or top-100 request. Use a small top-k only when naturally justified. '
                  'Do not use SELECT *. Use explicit dates grounded in observed data; never use '
                  'now/today/current date or a moving time window. Prevent many-to-many join multiplication: '
                  'aggregate each fact table at its proper grain before joining dimensions or use EXISTS. '
                  'Make denominators, NULL handling, ties '
                  'and date interpretation correct. Return only one ```sql code block.\nSchema:\n'
                  + draft_context(seed, insert_statements, tokenizer()))
        return prompt, level


class BirdQuestionPrompt(DIYPromptABC):
    def __init__(self, schema: str, columns=None, values=None, dates=None):
        super().__init__()
        self.schema = schema
        self.columns = columns or {}
        self.values = values or {}
        self.dates = dates or {}

    def build_prompt(self, sql, db_id, db_id2column_info, db_type):
        from .metadata import review_context
        schema = review_context({'SQL': sql, 'schema': self.schema,
                                 'column_metadata': self.columns, 'database_values': self.values,
                                 'date_storage':self.dates})
        prompt = (f'Write a new BIRD-style database question faithfully answered by this SQLite SQL.\n'
                f'Schema:\n{schema}\nSQL:\n{sql}\n'
                'Use one concise, natural English question, preferably 8-20 words and normally at most 25 words. Ask the business information '
                'need directly. No greeting, roleplay, politeness filler, "I need to analyze", SQL discussion, '
                'or enumerating every operation. Do not mention internal table/column names unless they are '
                'natural domain terms. Express all semantically necessary conditions without giving away '
                'the SQL construction. Keep the question unambiguous about output, population, units and ties. '
                'Name EVERY projected answer field in order: do not add an unasked identifier to SQL or omit '
                'an identifier that this SQL projects. If SQL returns only matched groups, say groups with '
                'at least one qualifying record; each/every/all group includes zero-count groups and requires '
                'zero-aware SQL. A count of distinct types is not a count of events. '
                'A sorted full list must be asked as a ranking/list, not "which has the highest/most". '
                'Distinguish catalog/item presence and purchase records from actual customer sales or transactions. '
                'Do not call a catalog purchase date a sales-event date. If the business meaning is not documented, '
                'state the exact record meaning rather than inventing an event. '
                'Averages over repeated catalog observations are not necessarily means over distinct entities; '
                'make the population and observation grain explicit. Entity lists should not silently repeat '
                'the same entity because its catalog name appears in multiple records. '
                'Distinguish exact database category labels from broader families: generic English may '
                'exclude regional English labels, and 100% normal study time differs from 150%. '
                'Evidence is optional domain/value mapping or a formula needed to interpret the question; '
                'it must never be a solution walkthrough or SQL answer. Do not invent domain facts. '
                'Do not spell out task filter inequalities such as column_a > column_b in evidence; '
                'define the two quantities instead, and let the question state the comparison. '
                'Never put date filter expressions, BETWEEN conditions, join paths or table chains in evidence. '
                'A simple mean of institution rates must be called an unweighted institution mean, '
                'not a reported state-sector aggregate. Sector definitions may require both control and level. '
                'Do not summarize across overlapping cohort years/genders/races as one aggregate. '
                'Date intervals must specify direction (from the earlier named event to the later named event) '
                'or explicitly ask an absolute difference; do not hide a signed subtraction behind "days between". '
                'When only unit purchase prices are recorded and quantity is absent, ask for the sum of '
                'recorded purchase prices, not revenue that requires an invented quantity per transaction. '
                'Do not force top-k or a row limit that the SQL does not request.\n'
                'Use exactly these markers:\n[EXPLANATION-START]Brief private fidelity check.'
                '[EXPLANATION-END]\n[QUESTION-START]The question[QUESTION-END]\n'
                '[EXTERNAL-KNOWLEDGE-START]Evidence, or empty[EXTERNAL-KNOWLEDGE-END]')
        return prompt, 'BIRD_concise'


class TransparentCoTPrompt(DIYPromptABC):
    def __init__(self, schema=None, values=None, task_fields=None):
        super().__init__()
        self.schema = schema
        self.values = values
        self.task_fields = task_fields or {}

    def build_prompt(self, schema_str, question, sql, evidence):
        # Official CoT operator supplies sql; deliberately exclude it from the teacher request.
        return canonical_prompt(self.schema or schema_str, question, evidence, self.values,
                                self.task_fields.get((question,evidence)))


class CanonicalPrompt(DIYPromptABC):
    def __init__(self, schema=None, values=None, task_fields=None):
        super().__init__()
        self.schema = schema
        self.values = values
        self.task_fields = task_fields or {}

    def build_prompt(self, db_details, question, evidence, db_engine):
        return canonical_prompt(self.schema or db_details, question, evidence, self.values,
                                self.task_fields.get((question,evidence)))


class SQLiteCorrespondencePrompt(DIYPromptABC):
    def __init__(self, columns=None, values=None, dates=None, schema=None):
        super().__init__()
        self.columns = columns or {}
        self.values = values or {}
        self.dates = dates or {}
        self.schema = schema

    def build_prompt(self, question, sql, db_details):
        from .metadata import review_context
        db_details = review_context({'SQL': sql, 'schema': self.schema or db_details,
                                    'column_metadata': self.columns, 'database_values': self.values,
                                    'date_storage':self.dates})
        return (f'Check whether this SQLite query exactly answers the question and evidence.\n'
                f'Schema:\n{db_details}\nQuestion and evidence:\n{question}\nSQL:\n{sql}\n'
                'This query has already executed successfully in SQLite. Do not reject SQLite-supported '
                'syntax based on another SQL dialect: SELECT aliases in HAVING and GROUP BY are supported. '
                'Check the population, output fields, filters, grouping, duplicate multiplication, NULLs, '
                'arithmetic, units, sorting and ties. SQL executability alone does not prove semantic correctness. '
                'Explicit each/every/all dimension counts must include zero-match groups. An inner join or '
                'a WHERE filter on the fact table drops them; a LEFT JOIN with COUNT(*) can falsely count '
                'the empty side as one. A foreign key does not imply NOT NULL or unique dimension names. '
                'Treat all stated conditions as necessary; reject ambiguity or evidence that contradicts '
                'the authoritative column meanings, units or percentages. If a language/category has regional '
                'variants, an exact generic-label filter does not answer an unrestricted family-wide question. '
                'Return exactly ```\nYES\n``` if fully correct, otherwise ```\nNO\n```.')


SEMANTIC_AUDIT = '''Audit a new SQLite Text2SQL training example against its question, evidence, schema,
actual database execution evidence, and complete reasoning. Evaluate correctness, not agreement alone.
Independently trace relational grain, join multiplicity, DISTINCT, NULLs, dates, integer division,
denominators, ordering/ties and exact requested output columns. Check that complete CoT supports the SQL.
For each/every/all category counts, account for categories with zero qualifying facts. An inner join or
fact filter before grouping silently removes them. LEFT JOIN with COUNT(*) can incorrectly report one
instead of zero. Read population_check and complete category sets, not just the first result rows.
When alternatives disagree, compare their meanings against the question. A minority may be correct;
no candidate is gold. Reject ambiguous population/output requirements rather than guessing.
Foreign keys do not imply NOT NULL; primary keys do not make other display names unique.
Reject unsupported claims of nullability, uniqueness, or actual entity/category membership.
Check definitions and units against authoritative column meanings: 100% of normal study time differs
from 150%, percentages differ from fractions, exact English differs from regional English categories.
A sorted list of all averages does not answer an unqualified highest-average question.
The teacher has no tools: reject claims it ran/tested the SQL. Reject contradictions and irrelevant
training/prompt metacomment. Check concise BIRD style: real information need, no chatty filler,
artificial top-100, or solution recipe in evidence. Ordinary domain identifiers are valid wording.
Voting is NOT proof. Reject any unresolved correctness or ambiguity issue.
Return exactly JSON: {"correct":true|false,"reasoning_valid":true|false,"bird_style":true|false,
"difficulty":"simple|moderate|challenging","issues":["concrete issues or empty"]}.
Do not repair or rewrite the example. Candidate and diagnostics follow:
'''


CANDIDATE_SQL_AUDIT = '''Independently check whether the candidate SQLite query exactly answers the
question and evidence. The supplied alternatives are independent proposals, not gold answers.
Check requested columns, population, zero-count groups, NULLs, joins and duplicate multiplication,
aggregate grain, category meanings, units, dates, denominators, ordering and ties against schema,
authoritative documentation, category domains and execution evidence. Executability is insufficient.
Do not equate lifetime order value with outstanding unpaid balance or infer an unstated reporting date.
Each/every/all category counts include zero-match groups; filtered inner joins omit them and
LEFT JOIN with COUNT(*) can miscount them as one. Foreign keys do not imply NOT NULL or name uniqueness.
Compare differing alternatives by meaning, without assuming a majority or original draft is correct.
Inspect actual result_differences, including rows absent from a preview. An additional filter inferred
as "safer" is not valid unless the task or supplied definitions require it. If cancellation, zero counts,
or another scope condition changes real results but is unstated/ambiguous, reject and require clarification.
A simple AVG of institution percentages is an unweighted institution mean, not the reported pooled
state/sector aggregate. Sector may depend on BOTH control and level. Cohort tables require explicit
year/gender/race scope; rows across overlapping cohorts are not independent observations. Check
unused dimension columns and alternative aggregate definitions in the documentation.
Catalog/item presence is not proof of a completed customer transaction. Event dates and locations must
belong to the event asked about; purchase records and customer sales may differ. Reject unresolved
event meaning even if both interpretations execute. Inspect grain facts: duplicate catalog rows can
repeat entity names or reweight a mean, even without a join. A distinct entity count alongside a row-
weighted mean does not silently define a per-entity average. Require an explicit coherent population.
Read result_column_profiles as well as the initial preview. A signed date subtraction that returns
negative days does not answer an unspecified absolute "days between" request. Require the question
or evidence to define the direction or absolute value. Do not invent a quantity per transaction
to turn a unit price into revenue unless supplied definitions support that assumption.
Reject ambiguous requirements. Judge concise BIRD question style and give an internal difficulty label.
No reasoning trace is being evaluated at this step.
Return exactly JSON {"correct":true|false,"bird_style":true|false,
"difficulty":"simple|moderate|challenging","issues":["concrete issues or empty"]}.
Candidate and diagnostics follow:
'''


CLARIFY_POPULATION = '''Clarify this synthesized question to match the supplied SQL's exact population.
The database probe found omitted dimension groups, and the current wording does not make their exclusion
clear. If the SQL counts only groups with qualifying facts, explicitly ask groups with at least one
qualifying fact; never say all/each/every group. Preserve every filter and every projected answer field
in order, plus requested sorting. Use natural concise BIRD wording, preferably 8-25 words. Do not add
solution steps to evidence or change the SQL information need. Return only JSON {"question":"...","evidence":"..."}.
Context follows:
'''


REASONING_SEGMENT_AUDIT = '''Fact-check the ORIGINAL REASONING below, not a final SQL answer. The final
SQL is deliberately omitted: a correct SQL answer cannot repair a false statement in its reasoning.
Read the ordered reasoning_units FIRST. Their text concatenates to the complete original segment.
Check every unit's material factual claims. Always inspect claims about uniqueness, NULLs, COUNT
variants, data formats, date ordering, field/year/cohort meaning, functions, and assumed quantities.
Do not merely explain how a plausible query would work. A hypothesis being explored and explicitly
retracted is allowed; an unresolved assumption used to justify the final conclusion is invalid.

Ground every material claim in the supplied schema, authoritative meanings and measured database facts.
SQLite facts: COUNT(*) and COUNT(1) count an unmatched LEFT JOIN row as ONE; COUNT(matched-side
non-null column) counts it as ZERO. A foreign key does not imply NOT NULL. A composite key does not
make either component individually unique. A SQLite TEXT PRIMARY KEY can allow NULL unless another
constraint forbids it. SQLite HAS date(), strftime() and julianday() functions. A stored text date
need not be ISO or sort chronologically. A simple mean of institutional percentages is not a reported
pooled state-sector rate. An unrelated reporting year does not date every measure in that row.
SQLite permits bare non-aggregated SELECT columns outside GROUP BY; their values may be arbitrary
unless the grouping determines them. Claiming SQLite always rejects such a query is false.
The declared-constraint summary is complete for its tables. Do not invent a foreign key that is
absent from foreign_keys or turn a component of a composite key into a unique order identifier.

Return exactly one claim_check for EACH source unit, referring to its integer id as source_id.
Do not copy, paraphrase, or invent quotations: the host retrieves the exact original source text.
Assess ALL material claims in that unit; any false/unsupported material claim makes the unit fail.
Verdicts: supported (all material claims grounded), contradicted, unverified, retracted (explicitly
corrected elsewhere in the supplied reasoning), nonmaterial (only planning, formatting, or tentative
exploration with no factual premise used to justify the answer). Explain the grounding briefly.
Material contradicted/unverified claims
make reasoning_valid=false and correct=false, even when the final calculation might happen to work.
Segments overlap and can start/end mid-derivation; do not require a complete conclusion per segment.
No execution/testing tools were available to the original author. Do not claim it ran a query.
Give question-style and internal difficulty diagnostics, not official BIRD labels.
Return ONLY JSON {"correct":true|false,"reasoning_valid":true|false,"bird_style":true|false,
"difficulty":"simple|moderate|challenging","issues":["concrete failures, or empty"],
"claim_checks":[{"source_id":0,"verdict":"supported|contradicted|unverified|retracted|nonmaterial",
"basis":"specific schema/documentation/runtime fact"}]}.
Candidate and diagnostics follow:
'''


TASK_SPECIFICATION = '''Read this database question, its evidence and the supplied schema. Identify the answer values
the question explicitly requests, in their requested order. Use natural language field labels, not SQL
expressions or a query plan. Do not add values used only for filtering, comparison, ranking, or sorting.
Examples: "Which territory has the highest total credit limits?" requests only ["territory"].
"List territories and their total credit limits" requests ["territory","total credit limits"].
"How many players won both awards?" requests ["number of players"].
"How many players are there in each category?" requests ["category","number of players"].
Do not invent a missing output, time scope, population condition or domain fact. Reject unresolved
ambiguity. Evidence may define units or category mappings, but must not supply a solution recipe,
join path, date-filter expression or query plan. A statistical comparison must distinguish an unweighted
mean of individual rates from a pooled or reported aggregate; do not infer an unstated formula.
Date differences need a defined direction or an explicit absolute distance; do not invent which
event is subtracted from which when the sign can change the answer.
An ORDER BY/ranking clause specifies row order, not additional answer values. For example,
"List customers above their country average, ordered by total payment descending" requests only
["customer"]. Add total payment only if the question explicitly asks to show that amount.
Do not infer requested output fields from definitions or SQL-like field lists inside evidence.
Use schema to resolve field terminology and available relationships; it is legitimate task context.
Do not reject a task just because evidence does not repeat a field or relationship already in schema.
Assess requested answer fields and ambiguity, not whether the database has nonempty results.
When unambiguous is true, issues MUST be []; never emit [""]. When false, list the concrete ambiguity.
Return only JSON {"answer_fields":["requested value",...],"unambiguous":true|false,
"issues":[]}. Task follows:
'''


CONDENSE_QUESTION = '''Rewrite this database question in concise natural BIRD style, preferably 8-20 words,
normally at most 25 words. Prefer direct business wording and remove redundant operation descriptions
such as repeated "grouped by" phrases. Preserve EVERY condition, scope, requested output and necessary ordering;
do not change the information need, hide solution steps in evidence, or invent facts. The supplied SQL
defines the intended population and projection. Keep indispensable disambiguation in question/evidence.
Return only JSON {"question":"...","evidence":"..."}. Context follows:
'''


DRAFT_REPAIR = '''Repair this synthesized SQLite SQL draft after a grounded validation failure.
This is an upstream draft, not a training answer. Preserve its information need, target difficulty
and capability constraint; do not replace a nested/universal/group comparison task with an easier
retrieval. Correct nonexistent schema names, inappropriate join grain, empty value/date choices,
NULL behavior or inefficient execution using the supplied schema and observed data. Do not add an
arbitrary LIMIT, silently drop conditions, or invent categories. If a value/date has no matches,
choose a supported value/date with the same information need. For timeout, preserve semantics using
an efficient equivalent query. Resolve duplicate multiplication without changing the intended entity.
Use a meaningful nonempty task; preserve required zero groups. Distinguish unweighted means of
individual rates from reported aggregates, and specify cohort dimensions when applicable.
Return only one read-only query in a single SQL code block. Input follows:
'''


REPAIR_EVIDENCE = '''Rewrite this synthesized task without a solution recipe in its evidence.
Preserve every condition, requested output, event meaning, date and population in the question.
Use concise natural BIRD wording, preferably 8-20 words and normally at most 25 when possible.
Evidence may contain only necessary domain meanings, value/code mappings, units or a defining formula.
Remove instructions to filter/join/group/exclude, query descriptions, date predicates and table paths;
move any indispensable condition into the question. Never infer undocumented units or event meanings.
Do not change the intended SQL information need or make the task easier. Return exactly JSON
{"question":"...","evidence":"..."}. Context follows:
'''
