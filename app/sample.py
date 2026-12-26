"""Bundled sample notes so the app is testable with zero setup.

Seeded into every new session's library as "Generative AI Basics (sample)".
In demo mode (no API key) answers are quoted from these pages; with a key,
the same pages ground written answers with citations.
"""

SAMPLE_NAME = "Generative AI Basics (sample)"

SAMPLE_PAGES = [
    (
        "What is Generative AI?\n\n"
        "Generative AI is a branch of artificial intelligence that creates new content "
        "such as text, images, audio, and code. A discriminative model learns the "
        "boundary between classes and predicts a label, written as P(y|x). A generative "
        "model instead learns the distribution of the data itself, P(x), so it can "
        "sample brand new examples that look like the training data. Large language "
        "models (LLMs) are generative models trained to predict the next token in a "
        "sequence, which lets them write paragraphs, answer questions, and generate code."
    ),
    (
        "Tokens and Embeddings\n\n"
        "Before a language model reads text, the text is split into tokens, which are "
        "small pieces of words. Each token is converted into an embedding, a list of "
        "numbers (a vector) that captures the meaning of the token. Tokens with similar "
        "meanings get embeddings that point in similar directions, so the distance "
        "between two embeddings tells us how related their meanings are. This is the "
        "same idea used by retrieval systems: a question and a paragraph about the "
        "same topic end up close together in embedding space."
    ),
    (
        "The Transformer and Attention\n\n"
        "The Transformer architecture, introduced in the 2017 paper 'Attention Is All "
        "You Need', replaced recurrence with self-attention. In self-attention, every "
        "token produces a query, a key, and a value vector. The attention score between "
        "two tokens is the dot product of one token's query with another token's key, "
        "scaled by the square root of the key dimension. These scores are normalised "
        "with softmax and used to mix the value vectors, so each token gathers "
        "information from the tokens most relevant to it. Multi-head attention runs "
        "several attention operations in parallel so the model can track different "
        "kinds of relationships at the same time."
    ),
    (
        "How LLMs Are Trained\n\n"
        "Training a large language model usually has three stages. First, pre-training: "
        "the model reads a huge corpus of text and learns to predict the next token, "
        "which builds general knowledge of language. Second, supervised fine-tuning "
        "(SFT): the model is trained on example conversations so it learns to follow "
        "instructions and answer helpfully. Third, alignment with human feedback, such "
        "as RLHF (reinforcement learning from human feedback) or DPO (direct preference "
        "optimisation), teaches the model to prefer answers that humans rate as more "
        "helpful, honest, and harmless."
    ),
    (
        "Retrieval-Augmented Generation (RAG)\n\n"
        "Retrieval-Augmented Generation, or RAG, grounds a language model's answers in "
        "external documents. The documents are split into chunks, each chunk is turned "
        "into an embedding, and the embeddings are stored in a vector database. When a "
        "user asks a question, the question is embedded too, and the most similar "
        "chunks are retrieved by cosine similarity. Those chunks are pasted into the "
        "prompt as sources, and the model writes an answer based on them, ideally with "
        "citations. RAG reduces hallucination because the model can point to evidence, "
        "and it keeps answers up to date because documents can be re-indexed without "
        "retraining the model."
    ),
    (
        "Sampling: Temperature, Top-k and Top-p\n\n"
        "When a language model generates text, it produces a probability for every "
        "possible next token and then samples one. Temperature controls randomness: a "
        "low temperature makes the model pick the most likely tokens and sound focused, "
        "while a high temperature makes output more varied and creative. Top-k sampling "
        "restricts the choice to the k most likely tokens. Top-p sampling, also called "
        "nucleus sampling, restricts the choice to the smallest set of tokens whose "
        "combined probability reaches p. For factual question answering, a low "
        "temperature is usually preferred."
    ),
    (
        "Hallucination and Evaluation\n\n"
        "Hallucination is when a model produces fluent text that is factually wrong or "
        "unsupported by its sources. It happens because the model predicts plausible "
        "text, not verified truth. Ways to reduce hallucination include retrieval with "
        "citations, asking the model to answer only from provided sources, lowering the "
        "temperature, and evaluating answers against a test set with known answers. "
        "Good evaluation measures both correctness and whether every claim is supported "
        "by a cited source, which is called faithfulness or groundedness."
    ),
    (
        "Agents and Tools\n\n"
        "An AI agent is a system where a language model plans steps, calls tools such as "
        "search, calculators, or APIs, observes the results, and decides what to do next. "
        "Unlike a plain chatbot that only replies with text, an agent can take actions "
        "in a loop until a goal is reached. Guardrails matter for agents: limit the "
        "tools available, require human approval for risky actions, validate tool inputs "
        "and outputs, and log every step so failures can be inspected afterwards."
    ),
]

SUGGESTED_QUESTIONS = [
    "What is the difference between generative and discriminative models?",
    "How does self-attention work in a Transformer?",
    "What are the three stages of training an LLM?",
    "How does RAG reduce hallucination?",
    "What do temperature, top-k and top-p control?",
]
