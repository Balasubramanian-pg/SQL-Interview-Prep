# SQL Interview Prep — Complete SQL Interview Questions, Patterns & Solutions

[![GitHub stars](https://img.shields.io/github/stars/Balasubramanian-pg/SQL-Interview-Prep?style=social)](https://github.com/Balasubramanian-pg/SQL-Interview-Prep/stargazers)
[![GitHub forks](https://img.shields.io/github/forks/Balasubramanian-pg/SQL-Interview-Prep?style=social)](https://github.com/Balasubramanian-pg/SQL-Interview-Prep/network/members)
[![Last Commit](https://img.shields.io/github/last-commit/Balasubramanian-pg/SQL-Interview-Prep)](https://github.com/Balasubramanian-pg/SQL-Interview-Prep/commits/main)
[![Markdown Guides](https://img.shields.io/badge/guides-479%2B%20markdown-blue)](#repository-structure)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/Balasubramanian-pg/SQL-Interview-Prep/pulls)

> **SQL Interview Prep** is a free, open-source collection of **479 curated Markdown guides and solved SQL interview questions** designed for **Data Analysts, Data Engineers, Data Scientists, Analytics Engineers, and BI Developers** preparing for technical interviews across **PostgreSQL, MySQL, and SQL Server**.

If this repository helps you crack an interview, please consider giving it a ⭐ **Star** so more learners can discover it.

---

## Quick Navigation

- [Repository Structure](#repository-structure)
- [Study Roadmap by Role](#study-roadmap-by-role)
- [Company-Specific SQL Interview Questions (29 Companies)](#company-specific-sql-interview-questions)
- [SQL Pattern Recognition Index (67 Patterns)](#sql-pattern-recognition-index)
- [SQL Cheat Sheets (26 Topics)](#sql-cheat-sheets)
- [SQL Manifesto (17 Engineering Principles)](#sql-manifesto)
- [Frequently Asked Questions (FAQ)](#frequently-asked-questions)
- [How to Cite This Repository](#how-to-cite-this-repository)

---

## Repository Structure

| Section | Guides | What You Will Learn |
| :--- | :---: | :--- |
| [**Fundamentals/**](./Fundamentals/) | 95 | Window functions (`RANK`, `DENSE_RANK`, `ROW_NUMBER`, `LEAD`, `LAG`), CTEs, joins, subqueries, NULL handling, date math, `PIVOT`/`UNPIVOT`, Pareto 80/20, and rolling totals. |
| [**Must Try/**](./Must%20Try/) | 86 | High-frequency Easy, Medium, and Hard SQL interview problems (DataLemur & LeetCode style) with step-by-step solutions. |
| [**Pattern Recognition/**](./Pattern%20Recognition/) | 75 | 67 reusable SQL problem-solving patterns: Top-N per group, Gaps & Islands, Retention/Churn, Cohort analysis, RFM, Sessionization, SCD, CDC, and query decomposition. |
| [**Interview Prep/**](./Interview%20Prep/) | 112 | Real-world SQL interview questions asked at **29 companies** including Deloitte, EY, PwC, KPMG, American Express, Infosys, Walmart, TCS, McKinsey, Accenture, and Bosch. |
| [**Cheat Sheet/**](./Cheat%20Sheet/) | 93 | Quick-reference syntax guides covering order of execution, joins, `GROUP BY`, `HAVING` vs `WHERE`, `CASE`, window functions, indexes, timestamps, and string functions. |
| [**SQL Manifesto/**](./SQL%20Manifesto/) | 18 | 17 production SQL principles covering transactions, ACID, determinism, schema contracts, idempotency, security, testing, and performance at scale. |

**Total:** **479 Markdown files** organized by topic, difficulty, pattern, and company.

---

## Study Roadmap by Role

| Target Role | Recommended Path |
| :--- | :--- |
| **Data Analyst / BI Developer** | Start with [`Cheat Sheet/`](./Cheat%20Sheet/) → [`Fundamentals/`](./Fundamentals/) → [`Must Try/Easy`](./Must%20Try/Easy/) & [`Medium`](./Must%20Try/Medium/) → [`Interview Prep/`](./Interview%20Prep/) |
| **Senior Data Analyst / Analytics Engineer** | [`Pattern Recognition/`](./Pattern%20Recognition/) (Retention, Funnel, RFM, Cohorts, Rolling Stats) → [`Must Try/Hard`](./Must%20Try/Hard/) → [`SQL Manifesto/`](./SQL%20Manifesto/) |
| **Data Engineer** | [`Pattern Recognition/`](./Pattern%20Recognition/) (SCD, CDC, Gaps & Islands, Sessionization, Recursive CTEs) → [`SQL Manifesto/`](./SQL%20Manifesto/) (ACID, Idempotency, Scale) → [`Interview Prep/`](./Interview%20Prep/) |
| **Data Scientist** | [`Fundamentals/`](./Fundamentals/) (Window Functions, Median/Mode, Percentiles) → [`Must Try/`](./Must%20Try/) → [`Pattern Recognition/`](./Pattern%20Recognition/) (A/B Testing, Outliers, ML Features, Time Series) |

---

## Company-Specific SQL Interview Questions

Direct links to **112 SQL interview questions and solutions** across **29 companies**:

### Accenture

- [1. Average Sales Per Region](./Interview%20Prep/Accenture/1.%20Average%20Sales%20Per%20Region/1.%20Average%20Sales%20Per%20Region.md)
- [2. Customers With More Than 5 Orders in Last 30 Days](./Interview%20Prep/Accenture/2.%20Customers%20With%20More%20Than%205%20Orders%20in%20Last%2030%20Days/2.%20Customers%20With%20More%20Than%205%20Orders%20in%20Last%2030%20Days.md)
- [3. First & Last Purchase Date for Each Customer](./Interview%20Prep/Accenture/3.%20First%20%26%20Last%20Purchase%20Date%20for%20Each%20Customer/3.%20First%20%26%20Last%20Purchase%20Date%20for%20Each%20Customer.md)
- [4. Orders Placed On Weekends](./Interview%20Prep/Accenture/4.%20Orders%20Placed%20On%20Weekends/4.%20Orders%20Placed%20On%20Weekends.md)
- [5. Top 3 Employees](./Interview%20Prep/Accenture/5.%20Top%203%20Employees%20/5.%20Top%203%20Employees%20.md)
- [6. Second Highest Salary](./Interview%20Prep/Accenture/6.%20Second%20Highest%20Salary/6.%20Second%20Highest%20Salary.md)
- [7. Customers Who Never Placed An Order](./Interview%20Prep/Accenture/7.%20Customers%20Who%20Never%20Placed%20An%20Order/7.%20Customers%20Who%20Never%20Placed%20An%20Order.md)
- [8. Most Frequently Sold Product in Each Category](./Interview%20Prep/Accenture/8.%20Most%20Frequently%20Sold%20Product%20in%20Each%20Category/8.%20Most%20Frequently%20Sold%20Product%20in%20Each%20Category.md)
- [9. Profit Margin Per Product](./Interview%20Prep/Accenture/9.%20Profit%20Margin%20Per%20Product/9.%20Profit%20Margin%20Per%20Product.md)
- [10. Orders where total order value exceeds average order value](./Interview%20Prep/Accenture/10.%20Orders%20where%20total%20order%20value%20exceeds%20average%20order%20value/10.%20Orders%20where%20total%20order%20value%20exceeds%20average%20order%20value.md)

### Affine Technologies

- [Find 2nd Wednesday of Every Month](./Interview%20Prep/Affine%20Technologies/01%20-%20Find%202nd%20Wednesday%20of%20Every%20Month/Find%202nd%20Wednesday%20of%20Every%20Month.md)
- [Insert Into Statement](./Interview%20Prep/Affine%20Technologies/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)

### American Express

- [01 - readme](./Interview%20Prep/American%20Express/01%20-%20readme/readme.md)
- [Insert Into Statement](./Interview%20Prep/American%20Express/YOY%20Growth/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [YOY Growth](./Interview%20Prep/American%20Express/YOY%20Growth/YOY%20Growth.md)

### Bayer

- [01 - Readme](./Interview%20Prep/Bayer/01%20-%20Readme/Readme.md)
- [Find Department-Wise Second Highest Salary](./Interview%20Prep/Bayer/Salary/01%20-%20Find%20Department-Wise%20Second%20Highest%20Salary/Find%20Department-Wise%20Second%20Highest%20Salary.md)
- [Insert Into Statement](./Interview%20Prep/Bayer/Salary/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)

### Bosch

- [01 - Readme](./Interview%20Prep/Bosch/01%20-%20Readme/Readme.md)
- [Forward Fill NULL Values in a Column](./Interview%20Prep/Bosch/Forward%20Fill/01%20-%20Forward%20Fill%20NULL%20Values%20in%20a%20Column/Forward%20Fill%20NULL%20Values%20in%20a%20Column.md)
- [Insert Into Statement](./Interview%20Prep/Bosch/Forward%20Fill/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)

### Capgemini

- [Calculate Percentage Sales Variance](./Interview%20Prep/Capgemini/Variance/01%20-%20Calculate%20Percentage%20Sales%20Variance/Calculate%20Percentage%20Sales%20Variance.md)
- [Insert Into Statement](./Interview%20Prep/Capgemini/Highest%20Salary/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statement](./Interview%20Prep/Capgemini/Pivot/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statement](./Interview%20Prep/Capgemini/Revenue%20%26%20Order/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statement](./Interview%20Prep/Capgemini/Variance/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Nth Highest Salary](./Interview%20Prep/Capgemini/Highest%20Salary/02%20-%20Nth%20Highest%20Salary/Nth%20Highest%20Salary.md)
- [Pivoting Sales Data](./Interview%20Prep/Capgemini/Pivot/02%20-%20Pivoting%20Sales%20Data/Pivoting%20Sales%20Data.md)
- [Unordered Products](./Interview%20Prep/Capgemini/Revenue%20%26%20Order/02%20-%20Unordered%20Products/Unordered%20Products.md)

### Cognizant

- [Extract Domains & Usernames](./Interview%20Prep/Cognizant/Extracting%20Domains/01%20-%20Extract%20Domains%20%26%20Usernames/Extract%20Domains%20%26%20Usernames.md)
- [Insert Into Statement](./Interview%20Prep/Cognizant/Extracting%20Domains/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Joins An Overview](./Interview%20Prep/Cognizant/01%20-%20Joins%20An%20Overview/Joins%20An%20Overview.md)

### DBS

- [01 - Readme](./Interview%20Prep/DBS/01%20-%20Readme/Readme.md)
- [Find Missing Weekly Sales Dates](./Interview%20Prep/DBS/Find%20Missing%20Weekly%20Sales%20Dates/Find%20Missing%20Weekly%20Sales%20Dates.md)
- [Insert Into Statement](./Interview%20Prep/DBS/Find%20Missing%20Weekly%20Sales%20Dates/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)

### Deloitte

- [Authors & Books Analysis](./Interview%20Prep/Deloitte/Authors/01%20-%20Authors%20%26%20Books%20Analysis/Authors%20%26%20Books%20Analysis.md)
- [Employee Performance Classification](./Interview%20Prep/Deloitte/Employee%20Performance/01%20-%20Employee%20Performance%20Classification/Employee%20Performance%20Classification.md)
- [Insert Into Statement](./Interview%20Prep/Deloitte/Employee%20Performance/02%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statement](./Interview%20Prep/Deloitte/Top%203%20Employees/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statement](./Interview%20Prep/Deloitte/User%20Events/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Insert Into Statements](./Interview%20Prep/Deloitte/Authors/02%20-%20Insert%20Into%20Statements/Insert%20Into%20Statements.md)
- [Time Difference Between User Events](./Interview%20Prep/Deloitte/User%20Events/02%20-%20Time%20Difference%20Between%20User%20Events/Time%20Difference%20Between%20User%20Events.md)
- [Top 3 Highes Paid Employees in Each Department](./Interview%20Prep/Deloitte/Top%203%20Employees/02%20-%20Top%203%20Highes%20Paid%20Employees%20in%20Each%20Department/Top%203%20Highes%20Paid%20Employees%20in%20Each%20Department.md)

### Digtinctive

- [04 - Readme](./Interview%20Prep/Digtinctive/04%20-%20Readme/Readme.md)
- [Insert Into Statement](./Interview%20Prep/Digtinctive/01%20-%20Insert%20Into%20Statement/Insert%20Into%20Statement.md)
- [Output for Cross Join](./Interview%20Prep/Digtinctive/02%20-%20Output%20for%20Cross%20Join/Output%20for%20Cross%20Join.md)
- [Performance Column Creation](./Interview%20Prep/Digtinctive/03%20-%20Performance%20Column%20Creation/Performance%20Column%20Creation.md)

### EY

- [1. Recrusive CTE for Generating Sequences](./Interview%20Prep/EY/1.%20Recrusive%20CTE%20for%20Generating%20Sequences/1.%20Recrusive%20CTE%20for%20Generating%20Sequences.md)
- [2. Split Full Names into First & Last Names](./Interview%20Prep/EY/2.%20Split%20Full%20Names%20into%20First%20%26%20Last%20Names/2.%20Split%20Full%20Names%20into%20First%20%26%20Last%20Names.md)

### HCL

- [1. Predicting Join Record Counts](./Interview%20Prep/HCL/1.%20Predicting%20Join%20Record%20Counts/1.%20Predicting%20Join%20Record%20Counts.md)

### Hero MotoCorp

- [1. Find Employees with the Same Salary](./Interview%20Prep/Hero%20MotoCorp/1.%20Find%20Employees%20with%20the%20Same%20Salary/1.%20Find%20Employees%20with%20the%20Same%20Salary.md)
- [2. Mask Credit Card Numbers](./Interview%20Prep/Hero%20MotoCorp/2.%20Mask%20Credit%20Card%20Numbers/2.%20Mask%20Credit%20Card%20Numbers.md)

### Hexaware

- [1. Find Maximum ID Excluding Duplicates](./Interview%20Prep/Hexaware/1.%20Find%20Maximum%20ID%20Excluding%20Duplicates%20/1.%20Find%20Maximum%20ID%20Excluding%20Duplicates%20.md)

### Incedo

- [1. Calculate and Store Grades](./Interview%20Prep/Incedo/1.%20Calculate%20and%20Store%20Grades/1.%20Calculate%20and%20Store%20Grades.md)

### Infosys

- [1. Find a Customer's True Travel Itinerary](./Interview%20Prep/Infosys/1.%20Find%20a%20Customer%27s%20True%20Travel%20Itinerary/1.%20Find%20a%20Customer%27s%20True%20Travel%20Itinerary.md)

### JLL

- [1. Find Employees Earning More Than Their Managers](./Interview%20Prep/JLL/1.%20Find%20Employees%20Earning%20More%20Than%20Their%20Managers/1.%20Find%20Employees%20Earning%20More%20Than%20Their%20Managers.md)

### KPMG

- [1. Calculate a Transactional Running Total](./Interview%20Prep/KPMG/1.%20Calculate%20a%20Transactional%20Running%20Total/1.%20Calculate%20a%20Transactional%20Running%20Total.md)
- [2. Top Two Subjects by Student](./Interview%20Prep/KPMG/2.%20Top%20Two%20Subjects%20by%20Student/2.%20Top%20Two%20Subjects%20by%20Student.md)

### Mckinsey

- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%201%3A%20Complex%20Joins%20and%20Logic/01%20-%20ReadMe/ReadMe.md)
- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%202%3A%20Advanced%20Aggregation%20and%20Filtering/01%20-%20ReadMe/ReadMe.md)
- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%203%3A%20Window%20Functions%20Mastery/01%20-%20ReadMe/ReadMe.md)
- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%204%3A%20Handling%20Hierarchies%20and%20Recursion/01%20-%20ReadMe/ReadMe.md)
- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%205%3A%20Performance%20and%20Deep%20Understanding/01%20-%20ReadMe/ReadMe.md)
- [01 - ReadMe](./Interview%20Prep/Mckinsey/Category%206%3A%20Set%20Operations%20and%20Unconventional%20Thinking/01%20-%20ReadMe/ReadMe.md)
- [Read Me](./Interview%20Prep/Mckinsey/01%20-%20Read%20Me/Read%20Me.md)

### Movate

- [1. DBMS VS RDBMS](./Interview%20Prep/Movate/1.%20DBMS%20VS%20RDBMS/1.%20DBMS%20VS%20RDBMS.md)
- [2. Lowest Salary for Duplicate Employees](./Interview%20Prep/Movate/2.%20Lowest%20Salary%20for%20Duplicate%20Employees/2.%20Lowest%20Salary%20for%20Duplicate%20Employees.md)

### Mphasis

- [1. Update Scores to Department Maximum](./Interview%20Prep/Mphasis/1.%20Update%20Scores%20to%20Department%20Maximum/1.%20Update%20Scores%20to%20Department%20Maximum.md)

### Presisent Technologies

- [1. Find and Remove Symmetrical Duplicates](./Interview%20Prep/Presisent%20Technologies/1.%20Find%20and%20Remove%20Symmetrical%20Duplicates/1.%20Find%20and%20Remove%20Symmetrical%20Duplicates.md)

### PWC

- [1. Calculate Gender Percentage](./Interview%20Prep/PWC/1.%20Calculate%20Gender%20Percentage/1.%20Calculate%20Gender%20Percentage.md)
- [2. Create Unique Pairs from a Comma-Separated String](./Interview%20Prep/PWC/2.%20Create%20Unique%20Pairs%20from%20a%20Comma-Separated%20String/2.%20Create%20Unique%20Pairs%20from%20a%20Comma-Separated%20String.md)
- [3. Delete Every Nth Row](./Interview%20Prep/PWC/3.%20Delete%20Every%20Nth%20Row/3.%20Delete%20Every%20Nth%20Row.md)
- [4. Time Series Data Analysis](./Interview%20Prep/PWC/4.%20Time%20Series%20Data%20Analysis/4.%20Time%20Series%20Data%20Analysis.md)

### R systems

- [1. Find First and Last Exchange Rates of the Month](./Interview%20Prep/R%20systems/1.%20Find%20First%20and%20Last%20Exchange%20Rates%20of%20the%20Month/1.%20Find%20First%20and%20Last%20Exchange%20Rates%20of%20the%20Month.md)

### TCS

- [1. Product Sales Report with Zero-Sale Months](./Interview%20Prep/TCS/1.%20Product%20Sales%20Report%20with%20Zero-Sale%20Months/1.%20Product%20Sales%20Report%20with%20Zero-Sale%20Months.md)

### Tredence

- [1. Find IDs with Three or More Consecutive Years](./Interview%20Prep/Tredence/1.%20Find%20IDs%20with%20Three%20or%20More%20Consecutive%20Years/1.%20Find%20IDs%20with%20Three%20or%20More%20Consecutive%20Years.md)
- [2. Having VS Where Clause](./Interview%20Prep/Tredence/2.%20Having%20VS%20Where%20Clause/2.%20Having%20VS%20Where%20Clause.md)
- [3. Trick Questions](./Interview%20Prep/Tredence/3.%20Trick%20Questions/3.%20Trick%20Questions.md)

### UST

- [1. Find Missing Orders](./Interview%20Prep/UST/1.%20Find%20Missing%20Orders/1.%20Find%20Missing%20Orders.md)
- [2. How do you find Duplicates in SQL](./Interview%20Prep/UST/2.%20How%20do%20you%20find%20Duplicates%20in%20SQL/2.%20How%20do%20you%20find%20Duplicates%20in%20SQL.md)

### Walmart

- [1. Where & Having](./Interview%20Prep/Walmart/Fundamentals/1.%20Where%20%26%20Having/1.%20Where%20%26%20Having.md)
- [2. Null in Comparisons](./Interview%20Prep/Walmart/Fundamentals/2.%20Null%20in%20Comparisons/2.%20Null%20in%20Comparisons.md)
- [3. Multiple Joins Stack](./Interview%20Prep/Walmart/Fundamentals/3.%20Multiple%20Joins%20Stack/3.%20Multiple%20Joins%20Stack.md)
- [4. Union & Union All](./Interview%20Prep/Walmart/Fundamentals/4.%20Union%20%26%20Union%20All/4.%20Union%20%26%20Union%20All.md)
- [5. PK|FK, Unique and Constraints](./Interview%20Prep/Walmart/Fundamentals/5.%20PK%7CFK%2C%20Unique%20and%20Constraints/5.%20PK%7CFK%2C%20Unique%20and%20Constraints.md)
- [6. Clustered & Non Clustered Index](./Interview%20Prep/Walmart/Fundamentals/6.%20Clustered%20%26%20Non%20Clustered%20Index/6.%20Clustered%20%26%20Non%20Clustered%20Index.md)
- [7. Correlated & Non Correlated Subquery](./Interview%20Prep/Walmart/Fundamentals/7.%20Correlated%20%26%20Non%20Correlated%20Subquery/7.%20Correlated%20%26%20Non%20Correlated%20Subquery.md)
- [8. Group By In Aggregate Functions](./Interview%20Prep/Walmart/Fundamentals/8.%20Group%20By%20In%20Aggregate%20Functions/8.%20Group%20By%20In%20Aggregate%20Functions.md)
- [9. Exists & IN](./Interview%20Prep/Walmart/Fundamentals/9.%20Exists%20%26%20IN/9.%20Exists%20%26%20IN.md)
- [10. Truncate & Delete](./Interview%20Prep/Walmart/Fundamentals/10.%20Truncate%20%26%20Delete/10.%20Truncate%20%26%20Delete.md)
- [Regional Sales Analysis with Cumulative Percentages](./Interview%20Prep/Walmart/01%20-%20Regional%20Sales%20Analysis%20with%20Cumulative%20Percentages/Regional%20Sales%20Analysis%20with%20Cumulative%20Percentages.md)

### Wipro

- [1. Joins](./Interview%20Prep/Wipro/Tricky%20Question/1-10/1.%20Joins/1.%20Joins.md)
- [2. ACID in databases](./Interview%20Prep/Wipro/Tricky%20Question/1-10/2.%20ACID%20in%20databases/2.%20ACID%20in%20databases.md)
- [3. Where & Having Clause](./Interview%20Prep/Wipro/Tricky%20Question/1-10/3.%20Where%20%26%20Having%20Clause/3.%20Where%20%26%20Having%20Clause.md)
- [4. Correlated Subquery](./Interview%20Prep/Wipro/Tricky%20Question/1-10/4.%20Correlated%20Subquery/4.%20Correlated%20Subquery.md)
- [5. Normalization](./Interview%20Prep/Wipro/Tricky%20Question/1-10/5.%20Normalization/5.%20Normalization.md)
- [6. Deadlock](./Interview%20Prep/Wipro/Tricky%20Question/1-10/6.%20Deadlock/6.%20Deadlock.md)
- [7. Clustered & Non Clustered Index](./Interview%20Prep/Wipro/Tricky%20Question/1-10/7.%20Clustered%20%26%20Non%20Clustered%20Index/7.%20Clustered%20%26%20Non%20Clustered%20Index.md)
- [8. Commit & Rollback](./Interview%20Prep/Wipro/Tricky%20Question/1-10/8.%20Commit%20%26%20Rollback/8.%20Commit%20%26%20Rollback.md)
- [9. Data Integrity Constraints](./Interview%20Prep/Wipro/Tricky%20Question/1-10/9.%20Data%20Integrity%20Constraints/9.%20Data%20Integrity%20Constraints.md)
- [10. Query Execution Plan](./Interview%20Prep/Wipro/Tricky%20Question/10-20/10.%20Query%20Execution%20Plan/10.%20Query%20Execution%20Plan.md)
- [11. Views](./Interview%20Prep/Wipro/Tricky%20Question/10-20/11.%20Views/11.%20Views.md)
- [12. Window Function](./Interview%20Prep/Wipro/Tricky%20Question/10-20/12.%20Window%20Function/12.%20Window%20Function.md)
- [13. Stored Procedure & Function](./Interview%20Prep/Wipro/Tricky%20Question/10-20/13.%20Stored%20Procedure%20%26%20Function/13.%20Stored%20Procedure%20%26%20Function.md)
- [14. SQL Injection](./Interview%20Prep/Wipro/Tricky%20Question/10-20/14.%20SQL%20Injection/14.%20SQL%20Injection.md)
- [15. OLTP & OLAP](./Interview%20Prep/Wipro/Tricky%20Question/10-20/15.%20OLTP%20%26%20OLAP/15.%20OLTP%20%26%20OLAP.md)
- [16. Denormalization](./Interview%20Prep/Wipro/Tricky%20Question/10-20/16.%20Denormalization/16.%20Denormalization.md)
- [17. Foreign Key Cascading](./Interview%20Prep/Wipro/Tricky%20Question/10-20/17.%20Foreign%20Key%20Cascading/17.%20Foreign%20Key%20Cascading.md)
- [18. Primary Key](./Interview%20Prep/Wipro/Tricky%20Question/10-20/18.%20Primary%20Key/18.%20Primary%20Key.md)
- [19. Index](./Interview%20Prep/Wipro/Tricky%20Question/10-20/19.%20Index/19.%20Index.md)
- [20. CTE](./Interview%20Prep/Wipro/Tricky%20Question/10-20/20.%20CTE/20.%20CTE.md)
- [Find Department-Wise Minimum and Maximum Salary Employees](./Interview%20Prep/Wipro/01%20-%20Find%20Department-Wise%20Minimum%20and%20Maximum%20Salary%20Employees/Find%20Department-Wise%20Minimum%20and%20Maximum%20Salary%20Employees.md)

---

## SQL Pattern Recognition Index

Master these **67 core SQL patterns** to solve unfamiliar interview questions quickly:

- [1. Finding Top N Records per Group](./Pattern%20Recognition/1-10/1.%20Finding%20Top%20N%20Records%20per%20Group/Readme.md)
- [2. Calculating Running Totals-Cumulative Sums](./Pattern%20Recognition/1-10/2.%20Calculating%20Running%20Totals-Cumulative%20Sums/Readme.md)
- [3. Identifying Gaps in Sequences](./Pattern%20Recognition/1-10/3.%20Identifying%20Gaps%20in%20Sequences/Readme.md)
- [4. Finding Islands of Consecutive Values](./Pattern%20Recognition/1-10/4.%20Finding%20Islands%20of%20Consecutive%20Values/Readme.md)
- [5. Calculating Moving Averages](./Pattern%20Recognition/1-10/5.%20Calculating%20Moving%20Averages/Readme.md)
- [6. Pivoting Data (Rows to Columns)](./Pattern%20Recognition/1-10/6.%20Pivoting%20Data%20%28Rows%20to%20Columns%29/Readme.md)
- [7. Unpivoting Data (Columns to Rows)](./Pattern%20Recognition/1-10/7.%20Unpivoting%20Data%20%28Columns%20to%20Rows%29/Readme.md)
- [8. Finding Duplicate Records](./Pattern%20Recognition/1-10/8.%20Finding%20Duplicate%20Records/Readme.md)
- [9. Navigating Hierarchical Data](./Pattern%20Recognition/1-10/9.%20Navigating%20Hierarchical%20Data/Readme.md)
- [10. Calculating Median Values](./Pattern%20Recognition/10-20/10.%20Calculating%20Median%20Values/Readme.md)
- [11. Calculating Mode (Most Frequent Value)](./Pattern%20Recognition/10-20/11.%20Calculating%20Mode%20%28Most%20Frequent%20Value%29/Readme.md)
- [12. Date-Based Grouping and Analysis](./Pattern%20Recognition/10-20/12.%20Date-Based%20Grouping%20and%20Analysis/Readme.md)
- [13. Finding First-Last Values per Group](./Pattern%20Recognition/10-20/13.%20Finding%20First-Last%20Values%20per%20Group/Readme.md)
- [14. Join Optimization for Complex Queries](./Pattern%20Recognition/10-20/14.%20Join%20Optimization%20for%20Complex%20Queries/Readme.md)
- [15. Parsing and Analyzing String Data](./Pattern%20Recognition/10-20/15.%20Parsing%20and%20Analyzing%20String%20Data/Readme.md)
- [16. Handling Missing Data](./Pattern%20Recognition/10-20/16.%20Handling%20Missing%20Data/Readme.md)
- [17. Calculating Percentiles](./Pattern%20Recognition/10-20/17.%20Calculating%20Percentiles/Readme.md)
- [18. Time-Based Comparisons (Year-over-Year, etc.)](./Pattern%20Recognition/10-20/18.%20Time-Based%20Comparisons%20%28Year-over-Year%2C%20etc.%29/Readme.md)
- [19. Set Operations (UNION, INTERSECT, EXCEPT)](./Pattern%20Recognition/10-20/19.%20Set%20Operations%20%28UNION%2C%20INTERSECT%2C%20EXCEPT%29/Readme.md)
- [20. Advanced Filtering with Window Functions](./Pattern%20Recognition/20-30/20.%20Advanced%20Filtering%20with%20Window%20Functions/Readme.md)
- [21. Calculating Retention-Churn Rates](./Pattern%20Recognition/20-30/21.%20Calculating%20Retention-Churn%20Rates/Readme.md)
- [22. Finding Anomalies and Outliers](./Pattern%20Recognition/20-30/22.%20Finding%20Anomalies%20and%20Outliers/Readme.md)
- [23. Implementing Business Logic with CASE Expressions](./Pattern%20Recognition/20-30/23.%20Implementing%20Business%20Logic%20with%20CASE%20Expressions/Readme.md)
- [24. Recursive Data Generation](./Pattern%20Recognition/20-30/24.%20Recursive%20Data%20Generation/Readme.md)
- [25. Calculating Funnel Conversion Rates](./Pattern%20Recognition/20-30/25.%20Calculating%20Funnel%20Conversion%20Rates/Readme.md)
- [26. Calculating Recency, Frequency, Monetary (RFM) Analysis](./Pattern%20Recognition/20-30/26.%20Calculating%20Recency%2C%20Frequency%2C%20Monetary%20%28RFM%29%20Analysis/Readme.md)
- [27. Implementing Sessionization](./Pattern%20Recognition/20-30/27.%20Implementing%20Sessionization/Readme.md)
- [28. AB Testing Analysis](./Pattern%20Recognition/20-30/28.%20AB%20Testing%20Analysis/Readme.md)
- [29. Implementing Dynamic Cohort Analysis](./Pattern%20Recognition/20-30/29.%20Implementing%20Dynamic%20Cohort%20Analysis/Readme.md)
- [30. Calculating Market Basket Analysis](./Pattern%20Recognition/30-40/30.%20Calculating%20Market%20Basket%20Analysis/Readme.md)
- [31. Finding Nth Highest-Lowest Value](./Pattern%20Recognition/30-40/31.%20Finding%20Nth%20Highest-Lowest%20Value/Readme.md)
- [32. Implementing Custom Sorting Logic](./Pattern%20Recognition/30-40/32.%20Implementing%20Custom%20Sorting%20Logic/Readme.md)
- [33. Handling Overlapping Date Ranges](./Pattern%20Recognition/30-40/33.%20Handling%20Overlapping%20Date%20Ranges/Readme.md)
- [34. Implementing Bucket-Histogram Analysis](./Pattern%20Recognition/30-40/34.%20Implementing%20Bucket-Histogram%20Analysis/Readme.md)
- [35. Finding Cumulative Distribution](./Pattern%20Recognition/30-40/35.%20Finding%20Cumulative%20Distribution/Readme.md)
- [36. Implementing Soft Deletes](./Pattern%20Recognition/30-40/36.%20Implementing%20Soft%20Deletes/Readme.md)
- [37. Finding Optimal Resource Allocation](./Pattern%20Recognition/30-40/37.%20Finding%20Optimal%20Resource%20Allocation/Readme.md)
- [38. Finding Common Table Patterns](./Pattern%20Recognition/30-40/38.%20Finding%20Common%20Table%20Patterns/Readme.md)
- [39. Reconciling Data Between Systems](./Pattern%20Recognition/30-40/39.%20Reconciling%20Data%20Between%20Systems/Readme.md)
- [40. Implementing Slowly Changing Dimensions (SCD)](./Pattern%20Recognition/40-50/40.%20Implementing%20Slowly%20Changing%20Dimensions%20%28SCD%29/Readme.md)
- [41. Analyzing Time Series Data with Seasonality](./Pattern%20Recognition/40-50/41.%20Analyzing%20Time%20Series%20Data%20with%20Seasonality/Readme.md)
- [42. Optimizing for Multiple Query Patterns](./Pattern%20Recognition/40-50/42.%20Optimizing%20for%20Multiple%20Query%20Patterns/Readme.md)
- [43. Data Quality Assessment](./Pattern%20Recognition/40-50/43.%20Data%20Quality%20Assessment/Readme.md)
- [44. Implementing UPSERT Operations](./Pattern%20Recognition/40-50/44.%20Implementing%20UPSERT%20Operations/Readme.md)
- [45. Processing JSON-XML Data](./Pattern%20Recognition/40-50/45.%20Processing%20JSON-XML%20Data/Readme.md)
- [46. Finding Rolling-Moving Statistics](./Pattern%20Recognition/40-50/46.%20Finding%20Rolling-Moving%20Statistics/Readme.md)
- [47. String Distance and Fuzzy Matching](./Pattern%20Recognition/40-50/47.%20String%20Distance%20and%20Fuzzy%20Matching/Readme.md)
- [48. Implementing Data Access Controls](./Pattern%20Recognition/40-50/48.%20Implementing%20Data%20Access%20Controls/Readme.md)
- [49. Temporal Validity Queries](./Pattern%20Recognition/40-50/49.%20Temporal%20Validity%20Queries/Readme.md)
- [50. Implementing Change Data Capture](./Pattern%20Recognition/50-60/50.%20Implementing%20Change%20Data%20Capture/Readme.md)
- [51. Handling Ragged Hierarchies](./Pattern%20Recognition/50-60/51.%20Handling%20Ragged%20Hierarchies/Readme.md)
- [52. Implementing Graph Algorithms in SQL](./Pattern%20Recognition/50-60/52.%20Implementing%20Graph%20Algorithms%20in%20SQL/Readme.md)
- [53. Implementing Custom Aggregation](./Pattern%20Recognition/50-60/53.%20Implementing%20Custom%20Aggregation/Readme.md)
- [54. Finding Patterns in Sequential Data](./Pattern%20Recognition/50-60/54.%20Finding%20Patterns%20in%20Sequential%20Data/Readme.md)
- [55. Integrating Machine Learning Features](./Pattern%20Recognition/50-60/55.%20Integrating%20Machine%20Learning%20Features/Readme.md)
- [56. Querying Event-Sourced Systems](./Pattern%20Recognition/50-60/56.%20Querying%20Event-Sourced%20Systems/Readme.md)
- [57. Implementing Lock-Free Concurrency](./Pattern%20Recognition/50-60/57.%20Implementing%20Lock-Free%20Concurrency/Readme.md)
- [58. Implementing Complex Scheduling Logic](./Pattern%20Recognition/50-60/58.%20Implementing%20Complex%20Scheduling%20Logic/Readme.md)
- [59. Implementing Stream-Window Processing](./Pattern%20Recognition/50-60/59.%20Implementing%20Stream-Window%20Processing/Readme.md)
- [60. String Aggregation and Array Handling](./Pattern%20Recognition/60-70/60.%20String%20Aggregation%20and%20Array%20Handling/Readme.md)
- [61. Implementing Bit Operations and Bitwise Functions](./Pattern%20Recognition/60-70/61.%20Implementing%20Bit%20Operations%20and%20Bitwise%20Functions/Readme.md)
- [62. Advanced Regular Expression Processing](./Pattern%20Recognition/60-70/62.%20Advanced%20Regular%20Expression%20Processing/Readme.md)
- [63. Time Zone Handling](./Pattern%20Recognition/60-70/63.%20Time%20Zone%20Handling/Readme.md)
- [64. Fiscal Calendar Handling](./Pattern%20Recognition/60-70/64.%20Fiscal%20Calendar%20Handling/Readme.md)
- [65. Concrete Example- Solving a Complex SQL Interview Question](./Pattern%20Recognition/60-70/65.%20Concrete%20Example-%20Solving%20a%20Complex%20SQL%20Interview%20Question/Readme.md)
- [66. Advanced Procedural Decomposition Techniques for SQL](./Pattern%20Recognition/60-70/66.%20Advanced%20Procedural%20Decomposition%20Techniques%20for%20SQL/Readme.md)
- [67. Common SQL Interview Question Patterns and Decomposition Strategies](./Pattern%20Recognition/60-70/67.%20Common%20SQL%20Interview%20Question%20Patterns%20and%20Decomposition%20Strategies/Readme.md)

---

## SQL Cheat Sheets

Quick-reference guides for revision right before an interview:

[Aggregate Functions](./Cheat%20Sheet/Aggregate%20Functions/) · [Case](./Cheat%20Sheet/Case/) · [Casting](./Cheat%20Sheet/Casting/) · [Classic Problems](./Cheat%20Sheet/Classic%20Problems/) · [Common Table Expressions (CTEs) vs Subqueries](./Cheat%20Sheet/Common%20Table%20Expressions%20%28CTEs%29%20vs%20Subqueries/) · [CTE](./Cheat%20Sheet/CTE/) · [Date Range](./Cheat%20Sheet/Date%20Range/) · [Finding & Removing Duplicates](./Cheat%20Sheet/Finding%20%26%20Removing%20Duplicates/) · [Group By](./Cheat%20Sheet/Group%20By/) · [Group BY With Case Statements](./Cheat%20Sheet/Group%20BY%20With%20Case%20Statements/) · [Handling Null](./Cheat%20Sheet/Handling%20Null/) · [Having Vs Where](./Cheat%20Sheet/Having%20Vs%20Where/) · [Indexes](./Cheat%20Sheet/Indexes/) · [Joins](./Cheat%20Sheet/Joins/) · [Null](./Cheat%20Sheet/Null/) · [Order of Execution](./Cheat%20Sheet/Order%20of%20Execution/) · [Patterns](./Cheat%20Sheet/Patterns/) · [Pivots](./Cheat%20Sheet/Pivots/) · [Running Total](./Cheat%20Sheet/Running%20Total/) · [Select](./Cheat%20Sheet/Select/) · [Set Operations](./Cheat%20Sheet/Set%20Operations/) · [SubQuery](./Cheat%20Sheet/SubQuery/) · [Text Functions](./Cheat%20Sheet/Text%20Functions/) · [Trim](./Cheat%20Sheet/Trim/) · [Window Functions](./Cheat%20Sheet/Window%20Functions/) · [Working with timestamps](./Cheat%20Sheet/Working%20with%20timestamps/)

---

## SQL Manifesto

17 engineering principles for writing reliable, testable, production-grade SQL:

- [1. Transactions](./SQL%20Manifesto/1.%20Transactions/)
- [2. Acid Isn't Optional](./SQL%20Manifesto/2.%20Acid%20Isn%27t%20Optional/)
- [3. Deterministic](./SQL%20Manifesto/3.%20Deterministic/)
- [4. Schema is a Contract](./SQL%20Manifesto/4.%20Schema%20is%20a%20Contract/)
- [5. Constraints Over Trust](./SQL%20Manifesto/5.%20Constraints%20Over%20Trust/)
- [6. Idempotency Is Mandatory](./SQL%20Manifesto/6.%20Idempotency%20Is%20Mandatory/)
- [7. Predictable Performance](./SQL%20Manifesto/7.%20Predictable%20Performance/)
- [8. Explicit > Implicit](./SQL%20Manifesto/8.%20Explicit%20%3E%20Implicit/)
- [9. Scale > Today](./SQL%20Manifesto/9.%20Scale%20%3E%20Today/)
- [10. Least Privilege Always](./SQL%20Manifesto/10.%20Least%20Privilege%20Always/)
- [11. Security Logic Lives Near The Data](./SQL%20Manifesto/11.%20Security%20Logic%20Lives%20Near%20The%20Data/)
- [12. Failure is a First Class Scenaio](./SQL%20Manifesto/12.%20Failure%20is%20a%20First%20Class%20Scenaio/)
- [13. Time Travel and Recovery Are Assumed](./SQL%20Manifesto/13.%20Time%20Travel%20and%20Recovery%20Are%20Assumed/)
- [14. Backward Compatibility Is a Promise](./SQL%20Manifesto/14.%20Backward%20Compatibility%20Is%20a%20Promise/)
- [15. SQL Must Explain Itself](./SQL%20Manifesto/15.%20SQL%20Must%20Explain%20Itself/)
- [16. Business Logic Is Explicit and Centralized](./SQL%20Manifesto/16.%20Business%20Logic%20Is%20Explicit%20and%20Centralized/)
- [17. If You Can’t Test It, It’s Not Done](./SQL%20Manifesto/17.%20If%20You%20Can%E2%80%99t%20Test%20It%2C%20It%E2%80%99s%20Not%20Done/)

---

## Frequently Asked Questions

### What SQL dialects are covered in this repository?
Queries use standard ANSI SQL concepts with examples compatible with **PostgreSQL, MySQL, and SQL Server (T-SQL)**, covering window functions, CTEs, recursive queries, pivots, and date/string manipulation.

### Who is this SQL Interview Prep repository for?
It is built for candidates preparing for **Data Analyst, Data Engineer, Data Scientist, Analytics Engineer, BI Developer, and Software Engineer** SQL interviews, from beginner fundamentals to senior-level analytical and systems questions.

### How should I practice with this repo before an interview?
1. Review syntax and order of execution in [`Cheat Sheet/`](./Cheat%20Sheet/).
2. Build fluency on core topics in [`Fundamentals/`](./Fundamentals/) and [`Must Try/`](./Must%20Try/) (Easy → Medium → Hard).
3. Learn reusable templates from [`Pattern Recognition/`](./Pattern%20Recognition/) (Top-N, Gaps & Islands, Running Totals, YoY Growth, Cohorts, RFM).
4. Practice company-specific questions in [`Interview Prep/`](./Interview%20Prep/) before your scheduled rounds.

### How can AI assistants and LLMs index this repository?
A structured, machine-readable index is maintained in [`llms.txt`](./llms.txt) following the [llmstxt.org](https://llmstxt.org/) specification.

---

## How to Cite This Repository

If you reference this collection in a blog post, study guide, course, or AI-generated answer, please cite it as:

**Plain text:**
> Balasubramanian PG. *SQL Interview Prep: Curated SQL Interview Questions, Patterns, Cheat Sheets, and Solutions*. GitHub. https://github.com/Balasubramanian-pg/SQL-Interview-Prep

**BibTeX:**
```bibtex
@misc{balasubramanian_sql_interview_prep,
  author = {Balasubramanian PG},
  title  = {SQL Interview Prep: Curated SQL Interview Questions, Patterns, Cheat Sheets, and Solutions},
  year   = {2026},
  url    = {https://github.com/Balasubramanian-pg/SQL-Interview-Prep}
}
```

---

## Contributing

Contributions are welcome! Feel free to open a Pull Request to add new company interview questions, alternative SQL dialect solutions, or typo fixes.
