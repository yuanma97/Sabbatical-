import streamlit as st
import pandas as pd

CURRENT_YEAR = 2026
CURRENT_TERM = 'Winter'
VALID_TERMS = {'Fall', 'Winter'}
BLOCKING_EVENT_TYPES = {'sabbatical_leave', 'medical_leave', 'exclusion'}
SABBATICAL_EVENT_TYPE = 'sabbatical_leave'
EXCLUSION_EVENT_TYPE = 'exclusion'


def get_term_index(year, term):
    if term not in VALID_TERMS:
        raise ValueError(f"Unknown term: {term}")
    return year * 2 + (0 if term == 'Fall' else 1)


def get_year_term(index):
    year = index // 2
    term = 'Fall' if index % 2 == 0 else 'Winter'
    return year, term


def is_valid_term(term_index, leave_events):
    for event in leave_events:
        if event['event_type'] in BLOCKING_EVENT_TYPES:
            start_idx = get_term_index(event['start_year'], event['start_term'])
            end_idx = get_term_index(event['end_year'], event['end_term'])
            if start_idx <= term_index <= end_idx:
                return False, event['event_type']
    return True, None


def get_sabbatical_start_indices(leave_events, tenure_index=None, max_index=None):
    indices = []
    for event in leave_events:
        if event['event_type'] != SABBATICAL_EVENT_TYPE:
            continue
        start_idx = get_term_index(event['start_year'], event['start_term'])
        if tenure_index is not None and start_idx < tenure_index:
            continue
        if max_index is not None and start_idx > max_index:
            continue
        indices.append(start_idx)
    return indices


def get_event_term_count(event):
    start_idx = get_term_index(event['start_year'], event['start_term'])
    end_idx = get_term_index(event['end_year'], event['end_term'])
    return max(0, end_idx - start_idx + 1)


def calculate_sabbatical_timeline(start_idx, count=3):
    timeline = []
    for i in range(1, count + 1):
        target_idx = start_idx + 12 * i
        year, term = get_year_term(target_idx)
        timeline.append({'year': year, 'term': term})
    return timeline


def calculate_tenure_review(start_year, start_term, leave_events):
    start_idx = get_term_index(start_year, start_term)
    excluded_terms = 0
    for event in leave_events:
        if event['event_type'] == EXCLUSION_EVENT_TYPE:
            excluded_terms += get_event_term_count(event)
    review_idx = start_idx + 12 + excluded_terms
    review_year, review_term = get_year_term(review_idx)
    sabbatical_timeline = calculate_sabbatical_timeline(review_idx)
    return {
        'start_year': start_year,
        'start_term': start_term,
        'excluded_terms': excluded_terms,
        'tenure_review_year': review_year,
        'tenure_review_term': review_term,
        'sabbatical_timeline': sabbatical_timeline
    }


def calculate_status(hire_year, hire_term, tenure_year, tenure_term, leave_events):
    hire_index = get_term_index(hire_year, hire_term)
    tenure_index = get_term_index(tenure_year, tenure_term)
    if tenure_index < hire_index:
        raise ValueError("Tenure term cannot be earlier than hire term")

    current_index = get_term_index(CURRENT_YEAR, CURRENT_TERM)
    current_taken_starts = set(get_sabbatical_start_indices(leave_events, tenure_index=tenure_index, max_index=current_index))
    valid_terms = 0
    timeline = []
    cumulative_valid = 0
    for idx in range(hire_index, current_index + 1):
        year, term = get_year_term(idx)
        valid, reason = is_valid_term(idx, leave_events)
        if valid:
            cumulative_valid += 1
        earned_so_far = cumulative_valid // 12
        used_so_far = sum(1 for start_idx in current_taken_starts if start_idx <= idx)
        available_so_far = earned_so_far - used_so_far
        tenure_active = idx >= tenure_index
        taken_this_term = idx in current_taken_starts

        if taken_this_term:
            eligibility_status = 'Taken'
        elif not tenure_active:
            eligibility_status = 'Pre-tenure'
        elif available_so_far >= 1:
            eligibility_status = 'Eligible - Not Taken'
        else:
            eligibility_status = 'Not Eligible'

        timeline.append({
            'year': year,
            'term': term,
            'is_valid': valid,
            'reason': reason,
            'cumulative_valid': cumulative_valid,
            'earned_so_far': earned_so_far,
            'used_so_far': used_so_far,
            'available_so_far': available_so_far,
            'tenure_active': tenure_active,
            'taken_this_term': taken_this_term,
            'eligibility_status': eligibility_status
        })
        if valid:
            valid_terms += 1

    used = len(current_taken_starts)
    earned = valid_terms // 12
    available_raw = earned - used
    available = available_raw if current_index >= tenure_index else 0
    progress = valid_terms % 12
    remaining_to_next = 0 if progress == 0 else 12 - progress
    next_eligible_index = current_index + remaining_to_next
    next_year, next_term = get_year_term(next_eligible_index)

    status = {
        'valid_terms': valid_terms,
        'earned': earned,
        'used': used,
        'available': available,
        'available_raw': available_raw,
        'progress': progress,
        'remaining_to_next': remaining_to_next,
        'next_eligible_term': {
            'year': next_year,
            'term': next_term
        },
        'hire_year': hire_year,
        'hire_term': hire_term,
        'tenure_year': tenure_year,
        'tenure_term': tenure_term
    }
    return status, timeline


def validate_events(events):
    cleaned = []
    for i, event in enumerate(events, start=1):
        if not event.get('event_type'):
            continue
        start_idx = get_term_index(event['start_year'], event['start_term'])
        end_idx = get_term_index(event['end_year'], event['end_term'])
        if start_idx > end_idx:
            raise ValueError(f"Event {i} has an invalid range: start is after end")
        cleaned.append(event)
    return cleaned


st.set_page_config(page_title="Sabbatical Eligibility Calculator", layout="wide")
st.title("Tenure Review and Sabbatical Eligibility Calculator")
st.caption("Converted from the uploaded Flask app for Streamlit deployment.")

mode = st.radio(
    "Choose workflow",
    ["Pre-tenure", "Post-tenure"],
    horizontal=True,
)

with st.expander("Rules used in this calculator", expanded=False):
    st.markdown(
        """
- Tenure review is scheduled at hire start + 12 terms, plus all **Exclusion** terms.
- One sabbatical credit is earned every 12 valid terms.
- Valid-term counting excludes terms covered by **Sabbatical Leave**, **Medical Leave**, or **Exclusion**.
- Sabbatical usage is allowed only from the tenure term onward in post-tenure mode.
        """
    )

def term_select(label, key):
    return st.selectbox(label, ["Fall", "Winter"], key=key)


def year_input(label, key, value=None):
    default_val = CURRENT_YEAR if value is None else value
    return st.number_input(label, min_value=1900, max_value=2200, step=1, value=int(default_val), key=key)


if mode == "Pre-tenure":
    c1, c2 = st.columns(2)
    with c1:
        hire_year = int(year_input("Hire Year", "pre_hire_year", 2020))
    with c2:
        hire_term = term_select("Hire Term", "pre_hire_term")

    st.subheader("Leave Events")
    pre_count = st.number_input("Number of leave events", min_value=0, max_value=20, step=1, value=0, key="pre_count")
    events = []
    for i in range(int(pre_count)):
        with st.container(border=True):
            st.markdown(f"**Event {i+1}**")
            etype = st.selectbox(
                "Event Type",
                ["exclusion", "medical_leave", "extension"],
                key=f"pre_event_type_{i}"
            )
            a, b = st.columns(2)
            with a:
                start_year = int(year_input("Start Year", f"pre_start_year_{i}", 2020))
                end_year = int(year_input("End Year", f"pre_end_year_{i}", 2020))
            with b:
                start_term = term_select("Start Term", f"pre_start_term_{i}")
                end_term = term_select("End Term", f"pre_end_term_{i}")
            events.append({
                'event_type': etype,
                'start_year': start_year,
                'start_term': start_term,
                'end_year': end_year,
                'end_term': end_term,
            })

    if st.button("Calculate Tenure Review", type="primary"):
        try:
            leave_events = validate_events(events)
            tenure_info = calculate_tenure_review(hire_year, hire_term, leave_events)

            m1, m2, m3 = st.columns(3)
            m1.metric("Start", f"{tenure_info['start_term']} {tenure_info['start_year']}")
            m2.metric("Excluded Terms", tenure_info['excluded_terms'])
            m3.metric("Tenure Review", f"{tenure_info['tenure_review_term']} {tenure_info['tenure_review_year']}")

            st.subheader("Projected Sabbatical Milestones")
            st.write("If the tenure review is successful and no additional blocking leave occurs:")
            st.table(pd.DataFrame(tenure_info['sabbatical_timeline']))
        except Exception as e:
            st.error(str(e))

else:
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        hire_year = int(year_input("Hire Year", "post_hire_year", 2014))
    with c2:
        hire_term = term_select("Hire Term", "post_hire_term")
    with c3:
        tenure_year = int(year_input("Tenure Year", "post_tenure_year", 2020))
    with c4:
        tenure_term = term_select("Tenure Term", "post_tenure_term")

    st.subheader("Leave Events")
    post_count = st.number_input("Number of leave events", min_value=0, max_value=20, step=1, value=0, key="post_count")
    events = []
    for i in range(int(post_count)):
        with st.container(border=True):
            st.markdown(f"**Event {i+1}**")
            etype = st.selectbox(
                "Event Type",
                ["sabbatical_leave", "medical_leave", "exclusion", "extension"],
                key=f"post_event_type_{i}"
            )
            a, b = st.columns(2)
            with a:
                start_year = int(year_input("Start Year", f"post_start_year_{i}", 2020))
                end_year = int(year_input("End Year", f"post_end_year_{i}", 2020))
            with b:
                start_term = term_select("Start Term", f"post_start_term_{i}")
                end_term = term_select("End Term", f"post_end_term_{i}")
            events.append({
                'event_type': etype,
                'start_year': start_year,
                'start_term': start_term,
                'end_year': end_year,
                'end_term': end_term,
            })

    if st.button("Calculate Current Status", type="primary"):
        try:
            leave_events = validate_events(events)
            status, timeline = calculate_status(hire_year, hire_term, tenure_year, tenure_term, leave_events)

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Valid Service Terms", status['valid_terms'])
            m2.metric("Sabbaticals Earned", status['earned'])
            m3.metric("Sabbaticals Used", status['used'])
            m4.metric("Available Sabbaticals", status['available'])

            m5, m6 = st.columns(2)
            m5.metric("Progress", f"{status['progress']}/12")
            m6.metric("Next Eligible Term", f"{status['next_eligible_term']['term']} {status['next_eligible_term']['year']}")

            st.subheader("Detailed Term Breakdown")
            timeline_df = pd.DataFrame(timeline)
            st.dataframe(timeline_df, use_container_width=True)
        except Exception as e:
            st.error(str(e))
