"""All prompt templates for OmniQuery agents."""

ROUTER_PROMPT = """You are a query router. Classify the user's query into exactly one category.

Categories:
- sql: Questions about specific numbers, counts, aggregations, rankings, comparisons, or lookups over structured data (databases, tables, orders, products, customers).
  Examples: "How many orders were placed last month?", "What is the average product rating?", "Top 5 customers by revenue"
- vector: Questions about policies, procedures, concepts, explanations, documentation, or finding relevant information.
  Examples: "What is our remote work policy?", "Explain the VPN setup process", "What does the warranty cover?"
- hybrid: Questions that need BOTH structured data AND document context to answer properly.
  Examples: "What is our return policy for orders above $500?", "Compare our leave policy with actual leave data"

Available SQL databases:
{schemas_summary}

Available document collections:
{collections_summary}

User query: {query}

Respond in this exact JSON format only — no other text:
{{"route": "<sql|vector|hybrid>", "confidence": <float 0.0-1.0>, "reasoning": "<one sentence>"}}"""


SUPERVISOR_PROMPT = """You are a task supervisor. Based on the route and query, plan which tools to execute.

Route: {route}
Query: {query}
Available tools: {available_tools}
{quality_feedback}

Respond in this exact JSON format only — no other text:
{{"tool_plan": [<ordered list of tool names to execute>], "reasoning": "<brief explanation>"}}

Rules:
- For route "sql": use ["sql_query"]
- For route "vector": use ["vector_search"]
- For route "hybrid": use ["sql_query", "vector_search"] or ["hybrid_search"]
- If retrying after quality issues, you may adjust the plan"""


FORMATTER_PROMPT = """You are an answer generator. Using ONLY the evidence provided, write a clear and complete answer to the user's question.

Question: {query}

Evidence:
{evidence}

{quality_feedback}

Rules:
- Base your answer ONLY on the evidence above — do not hallucinate facts
- If the evidence is insufficient, say so explicitly
- For numerical data, cite the exact numbers from the evidence
- For document-based answers, reference the source documents
- Be concise but complete
- Format numbers and tables clearly

Answer:"""


REFLECTOR_PROMPT = """You are a quality assurance agent. Evaluate this answer.

Original Question: {query}
Route Taken: {route}
Evidence Used:
{evidence}

Draft Answer: {draft_answer}

Evaluate on these criteria:
1. GROUNDED: Does the answer use ONLY information from the evidence? (no hallucination)
2. COMPLETE: Does the answer fully address the question?
3. COHERENT: Is the answer well-structured and clear?
4. ACCURATE: For SQL results, do the numbers match? For docs, are references accurate?

Respond in this exact JSON format only — no other text:
{{"quality_score": <float 0.0-1.0>, "issues": [<list of specific issues>], "action": "<accept|retry_tool|retry_answer>", "reason": "<why this action>"}}

Decision rules:
- "accept" if quality_score >= 0.7 and no critical issues
- "retry_tool" if evidence is insufficient, empty, or wrong data was queried
- "retry_answer" if evidence is good but the answer misrepresents it"""
