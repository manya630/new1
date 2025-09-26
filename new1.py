import json
import hashlib
import time
from typing import List, Dict, Any
from pathlib import Path

CHAIN_FILE = Path("chain.json")


class Block:
    def __init__(self, index: int, timestamp: float, transactions: List[Dict[str, Any]], previous_hash: str, nonce: int = 0):
        self.index = index
        self.timestamp = timestamp
        self.transactions = transactions
        self.previous_hash = previous_hash
        self.nonce = nonce
        self.hash = self.compute_hash()

    def compute_hash(self) -> str:
        block_string = json.dumps({
            'index': self.index,
            'timestamp': self.timestamp,
            'transactions': self.transactions,
            'previous_hash': self.previous_hash,
            'nonce': self.nonce
        }, sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            'index': self.index,
            'timestamp': self.timestamp,
            'transactions': self.transactions,
            'previous_hash': self.previous_hash,
            'nonce': self.nonce,
            'hash': self.hash
        }


class Blockchain:
    def __init__(self, difficulty: int = 2):
        self.difficulty = difficulty
        self.chain: List[Block] = []
        self.load_chain()

    def create_genesis(self) -> None:
        genesis = Block(0, time.time(), [{'from': 'SYSTEM', 'to': 'teacher', 'amount': 0, 'note': 'genesis'}], '0')
        genesis.hash = genesis.compute_hash()
        self.chain = [genesis]
        self.persist_chain()

    def load_chain(self) -> None:
        if CHAIN_FILE.exists():
            with CHAIN_FILE.open('r') as f:
                raw = json.load(f)
            self.chain = []
            for b in raw:
                block = Block(b['index'], b['timestamp'], b['transactions'], b['previous_hash'], b['nonce'])
                # keep the stored hash (trusting local file)
                block.hash = b.get('hash', block.compute_hash())
                self.chain.append(block)
        else:
            self.create_genesis()

    def persist_chain(self) -> None:
        with CHAIN_FILE.open('w') as f:
            json.dump([b.to_dict() for b in self.chain], f, indent=2)

    def last_block(self) -> Block:
        return self.chain[-1]

    def proof_of_work(self, block: Block) -> str:
        target = '0' * self.difficulty
        # ensure hash is computed initially (in case nonce was modified)
        block.hash = block.compute_hash()
        while not block.hash.startswith(target):
            block.nonce += 1
            block.hash = block.compute_hash()
        return block.hash

    def add_block(self, transactions: List[Dict[str, Any]]) -> Block:
        prev = self.last_block()
        new_block = Block(prev.index + 1, time.time(), transactions, prev.hash)
        self.proof_of_work(new_block)
        self.chain.append(new_block)
        self.persist_chain()
        return new_block

    def add_reward(self, to_user: str, amount: int = 1, note: str = 'mined reward') -> Block:
        tx = {'from': 'SYSTEM', 'to': to_user, 'amount': amount, 'note': note}
        return self.add_block([tx])

    def add_transfer(self, sender: str, recipient: str, amount: int, note: str = 'transfer') -> Block:
        tx = {'from': sender, 'to': recipient, 'amount': amount, 'note': note}
        return self.add_block([tx])

    def get_balances(self) -> Dict[str, int]:
        balances: Dict[str, int] = {}
        for b in self.chain:
            for tx in b.transactions:
                frm = tx.get('from')
                to = tx.get('to')
                amt = int(tx.get('amount', 0))
                if frm and frm != 'SYSTEM':
                    balances[frm] = balances.get(frm, 0) - amt
                if to:
                    balances[to] = balances.get(to, 0) + amt
        return balances

    def get_leaderboard(self, top_n: int = 10):
        balances = self.get_balances()
        sorted_list = sorted(balances.items(), key=lambda kv: kv[1], reverse=True)
        return sorted_list[:top_n]

    def get_chain_dict(self) -> List[Dict[str, Any]]:
        return [b.to_dict() for b in self.chain]


import os
import streamlit as st
import pandas as pd
from blockchain import Blockchain

st.set_page_config(page_title="Classroom Crypto", layout="wide")

# initialize blockchain (difficulty small for demo)
bc = Blockchain(difficulty=2)

st.title("📚 Classroom Crypto — Demo")

menu = st.sidebar.selectbox("Mode", ["Student", "Teacher", "View Chain"])

if menu == "Teacher":
    st.header("Teacher panel — award coins (mine)")
    with st.form("award_form"):
        student = st.text_input("Student username (case-sensitive)")
        amount = st.number_input("Amount (coins)", min_value=1, value=1)
        note = st.text_input("Note", value="reward for participation")
        submit = st.form_submit_button("Award (mine block)")
    if submit and student:
        block = bc.add_reward(student, int(amount), note)
        st.success(f"Mined block #{block.index} and awarded {amount} coin(s) to {student} — hash: {block.hash[:16]}...")

    st.subheader("Chain stats")
    st.write(f"Total blocks: {len(bc.chain)}")
    st.dataframe(pd.DataFrame(bc.get_chain_dict()))

elif menu == "Student":
    st.header("Student dashboard")
    username = st.text_input("Enter your username to continue")
    if username:
        balances = bc.get_balances()
        bal = balances.get(username, 0)
        col1, col2 = st.columns(2)
        with col1:
            st.metric("Your balance", bal)
            st.subheader("Send coins")
            with st.form("transfer_form"):
                to_user = st.text_input("Send to (username)")
                amt = st.number_input("Amount", min_value=1, value=1)
                note = st.text_input("Note", value="peer transfer")
                send = st.form_submit_button("Send")
            if send:
                if balances.get(username, 0) >= int(amt):
                    block = bc.add_transfer(username, to_user, int(amt), note)
                    st.success(f"Transfer successful — mined block #{block.index}")
                else:
                    st.error("Insufficient balance")
        with col2:
            st.subheader("Leaderboard")
            lb = bc.get_leaderboard(10)
            df = pd.DataFrame(lb, columns=["username", "balance"])
            st.dataframe(df)

elif menu == "View Chain":
    st.header("Full chain (read-only)")
    chain_df = pd.DataFrame(bc.get_chain_dict())
    st.dataframe(chain_df)

st.sidebar.markdown("---")
st.sidebar.subheader("Quick actions")
if st.sidebar.button("Reset chain (danger)"):
    # caution: regenerate genesis
    if os.path.exists("chain.json"):
        os.remove("chain.json")
    bc.create_genesis()
    st.sidebar.success("Chain reset to genesis. Refresh page.")

st.sidebar.markdown("Developed for classroom demo — not secure for production.")

