/*
 * Safe twin of SmartBugs-curated dataset/arithmetic/timelock.sol
 * (Apache-2.0, commit 230e649). Changed by the team: the addition is
 * checked for wrap-around before it is stored.
 */

 pragma solidity ^0.4.10;

 contract TimeLock {

     mapping(address => uint) public balances;
     mapping(address => uint) public lockTime;

     function deposit() public payable {
         balances[msg.sender] += msg.value;
         lockTime[msg.sender] = now + 1 weeks;
     }

     function increaseLockTime(uint _secondsToIncrease) public {
         require(lockTime[msg.sender] + _secondsToIncrease >= lockTime[msg.sender]);
         lockTime[msg.sender] += _secondsToIncrease;
     }

     function withdraw() public {
         require(balances[msg.sender] > 0);
         require(now > lockTime[msg.sender]);
         uint transferValue = balances[msg.sender];
         balances[msg.sender] = 0;
         msg.sender.transfer(transferValue);
     }
 }
