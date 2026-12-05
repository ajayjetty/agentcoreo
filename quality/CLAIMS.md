# What the README claims, and the proof

The first column is how the claim starts in the README. `tests/test_docs.py` fails when a claim has no row or a named test is gone.

| Claim | Proof |
|---|---|
| Read a file (text | test_read_file_reads_them_in_the_workspace, test_write_then_read_and_list, test_read_tool_runs_without_asking |
| Write a file in the workspace | test_write_waits_for_yes, test_card_says_what_is_there |
| Run a shell command in the workspace | test_shell_runs_in_workspace, test_card_says_what_the_command_may_change |
| Search the web | test_parse_search (a saved page; the live site is not tested) |
| Read a web page | test_link_the_model_made_up_asks, test_search_result_does_not_ask |
| Search or read documents | test_documents_search_and_read_whole, test_word_file |
| Remember or look up facts | test_memory_tools, test_remember_asks_once_outside_text_was_read |
| Forget a fact | test_forget_keeps_the_row, test_all_outward_tools_ask |
| Use a skill | test_skills |
| Save a skill | test_skills, test_all_outward_tools_ask |
| Open a page in headless Chrome | test_render_runs_scripts_through_the_proxy, test_all_outward_tools_ask |
| Send a message to your Slack | test_messages_reach_only_the_connected_place, test_one_yes_sends_one_message_once (a stand-in, not the real services) |
| Choose an option in a list | test_choosing_asks, test_choose_an_option |
| Open a page, click or type | test_card_shows_the_real_item_not_the_models_words, test_password_refused |
| Hand a piece of work to a helper | test_helper_changes_ask_too |
| The server only listens on 127.0.0.1 | test_guards, test_api_needs_the_key_from_the_start_link, test_other_local_site_refused |
| A link you did not type | test_link_the_model_made_up_asks, test_link_the_user_typed_does_not_ask_but_a_longer_one_does |
| Every tool run is logged | test_read_tool_runs_without_asking, test_write_waits_for_yes |
| Closing the window or pressing Stop | test_closing_the_window_while_waiting_counts_as_no, test_stop_while_waiting_counts_as_no |
| Keys are kept out of the database | test_settings_keep_key_out_of_database, test_commands_cannot_read_keys_from_the_environment |
| The workspace may not contain | test_workspace_holding_the_apps_own_data_refused |
| On macOS a command you approve | test_writes_outside_refused, test_offline_commands_reach_nothing, test_the_rest_of_home_cannot_be_read |
| **Goals** keep going | test_goal_works_until_the_check_passes, test_model_saying_done_does_not_finish_a_goal |
| **Brief** shows | test_goal_over_http_and_brief |
| **Read aloud** uses only | test_read_aloud_never_uses_an_online_voice (the sound itself is not tested) |
| **Costs** shows the tokens | test_tokens_always_dollars_only_from_entered_prices, test_warning_warns_and_never_stops |
| **Save chat** saves | test_chat_as_text_and_full_backup, test_everything_is_in_it |
| **Channels** connects | test_skills_and_channels |
| **Tasks** keeps requests | test_document_upload_forget_and_tasks |
| Fetching a page refuses | test_private_addresses_refused, test_redirect_to_private_refused |
| PDF and Word files need macOS | test_word_file, test_every_page_is_read, test_files_with_no_text_say_so |
| File tools refuse | test_paths_outside_workspace_refused, test_symlink_escape_refused |
| Shell commands start | test_shell_runs_in_workspace (the 5 minute stop is not tested) |
| **Stop** ends a reply | test_stop_skips_the_remaining_calls_but_keeps_history_valid, test_fork_copies_and_leaves_original |
| Every answer shows what | test_each_step_keeps_what_it_looked_at, test_answer_shows_what_was_looked_at |
| Find text in the workspace's files | test_finds_lines_and_stays_inside |
| Change part of a file | test_changes_only_that_text_after_a_yes, test_unclear_edits_are_refused_before_asking |
| **Files** keeps every file | test_put_back_and_put_back_again, test_put_back_stays_inside_the_workspace |
| **Close chat** and **Close** | test_a_chat, test_a_document |
| **Rename** names the open chat | test_a_renamed_chat_keeps_the_old_title, test_the_window_has_both, test_add_then_correct_keeps_the_old_value |
