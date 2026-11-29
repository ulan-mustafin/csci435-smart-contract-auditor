/*
 * Safe twin of SmartBugs-curated dataset/reentrancy/simple_dao.sol
 * (Apache-2.0, commit 230e649). Changed by the team: credit is reduced
 * before the external call, and a failed call reverts.
 */

pragma solidity ^0.4.2;

contract SimpleDAO {
  mapping (address => uint) public credit;

  function donate(address to) payable {
    credit[to] += msg.value;
  }

  function withdraw(uint amount) {
    if (credit[msg.sender]>= amount) {
      credit[msg.sender]-=amount;
      if (!msg.sender.call.value(amount)()) { throw; }
    }
  }

  function queryCredit(address to) returns (uint){
    return credit[to];
  }
}
