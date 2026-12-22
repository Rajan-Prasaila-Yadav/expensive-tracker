# Contributing to FinanceOS

Clone https://github.com/Rajan-Prasaila-Yadav/expensive-tracker and follow the README setup for backend and frontend. Use a separate local database and fictional accounts. Keep local credentials out of Git.

Before coding, search existing issues. For a new bug include the steps, expected result and actual result. Remove names, account details, tokens and transaction history from examples. Report suspected data exposure privately.

Branch from main. Keep each pull request focused on one behavior. Include migration instructions for schema changes and explain how to undo them. For a bug fix, add a regression test and record the exact test command and result.

## Checks for financial changes

- Transfer 25.50 between two same-currency accounts starting at 100.00 and 20.00. Expect 74.50 and 45.50, with a combined balance of 120.00.
- Verify a rejected transfer leaves both balances unchanged.
- Verify one local test user cannot see another test user's transactions in lists or totals.
- Check decimal rounding and month boundaries when changing reports.

For interface changes include a mobile screenshot with fictional data and describe keyboard behavior.
